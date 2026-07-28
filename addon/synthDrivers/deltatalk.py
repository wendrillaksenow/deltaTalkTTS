# synthDrivers/deltatalk.py
# A part of the deltaTalkTTS driver for NVDA (Non Visual Desktop Access)
# Copyright (C) 1997-2001 Denis R. Costa <denis@micropowerglobal.com> & MicroPower Software <www.micropower.ai>
# Copyright (C) 2024-2025 Patrick Barboza <patrickbarboza774@gmail.com> & Wendrill Aksenow Brandão <wendrillaksenow@gmail.com>
# This file is covered by the GNU General Public License.
# See the file COPYING for more details.

import os
import ctypes
import queue
import threading
import config
import nvwave
import wx
from ctypes import *
from synthDriverHandler import SynthDriver as SynthDriverBase
from synthDriverHandler import synthDoneSpeaking, SynthDriver, synthIndexReached, VoiceInfo
from logHandler import log
from speech.commands import IndexCommand, PitchCommand, RateCommand, VolumeCommand, CharacterModeCommand
import addonHandler
from globalPlugins import deltaTalkSettings
addonHandler.initTranslation()

# DeltaTalk error dictionary
ERROR_CODES = {
	0: {"code": 0, "literal": "TTS_SUCCESSFUL", "friendly": _("Operation completed successfully")},
	-1: {"code": -1, "literal": "TTS_NOT_INITIALIZED", "friendly": _("The synthesizer is not initialized")},
	-2: {"code": -2, "literal": "TTS_BUSY", "friendly": _("The synthesizer is busy processing another task")},
	-3: {"code": -3, "literal": "TTS_BAD_COMMAND", "friendly": _("Invalid command issued to the synthesizer")},
	-4: {"code": -4, "literal": "TTS_DSP_INIT_ERROR", "friendly": _("Failed to initialize audio processing subsystem")},
	-5: {"code": -5, "literal": "TTS_FILE_OPEN_ERROR", "friendly": _("Failed to open the required file")},
	-6: {"code": -6, "literal": "TTS_FILE_WRITE_ERROR", "friendly": _("Failed to write to the specified file")},
	-7: {"code": -7, "literal": "TTS_INIT_ENGINE_ERROR", "friendly": _("Failed to initialize the synthesizer engine")},
	-8: {"code": -8, "literal": "TTS_MEM_ALLOC_ERROR", "friendly": _("Insufficient memory to process the request")},
	-9: {"code": -9, "literal": "TTS_WAVEOUT_BUSY", "friendly": _("Audio device is already in use by another program")},
	-10: {"code": -10, "literal": "TTS_WAVEOUT_OPEN_ERROR", "friendly": _("Failed to open the audio device")},
	-11: {"code": -11, "literal": "TTS_WAVEOUT_WRITE_ERROR", "friendly": _("Failed to send audio buffer to the sound card")},
	-12: {"code": -12, "literal": "TTS_WAVEOUT_FORMAT_ERROR", "friendly": _("Audio format not supported by the sound card")},
	-13: {"code": -13, "literal": "TTS_WAVEOUT_NOT_AVAILABLE", "friendly": _("Audio output device is not available")},
	-14: {"code": -14, "literal": "TTS_WAVEOUT_ERROR", "friendly": _("Error communicating with the sound card driver")},
	-15: {"code": -15, "literal": "TTS_WAVEOUT_MEM_ALLOC_ERROR", "friendly": _("Insufficient memory to store synthesized audio")},
	-16: {"code": -16, "literal": "TTS_VALUE_OUT_OF_RANGE", "friendly": _("The provided value is out of range")},
	-17: {"code": -17, "literal": "TTS_PCM_FINISHED", "friendly": _("PCM audio processing completed")},
	-100: {"code": -100, "literal": "TTS_MBR_ERROR", "friendly": _("Internal signal processing error")},
	-103: {"code": -103, "literal": "TTS_DSP_NOT_FOUND", "friendly": _("DSP file not found")},
	-104: {"code": -104, "literal": "TTS_PROSODY_INIT_ERROR", "friendly": _("Prosody modeling file not found")},
	-106: {"code": -106, "literal": "TTS_NO_LICENSE", "friendly": _("The number of simultaneous instances of the synthesizer has been extrapolated")},
}

# Supported DSP modes
DSP_MODES = {
	"MULTIMEDIA": 0,
	"TELEPHONY": 1
}

# Constants for TTSENG_GenAudioBuffer
TTS_GENPCM_NEW_SIMPLE_BLOCK = 0
TTS_GENPCM_NEW_MULTI_BLOCK = 1
TTS_GENPCM_NEXT_BLOCK = 2
TTS_GENPCM_16BITS = 0
TTS_GENPCM_8BITS = 1
TTS_GENPCM_ULAW = 2
TTS_GENPCM_ALAW = 3
TTS_PCM_FINISHED = -17

# DeltaTalk Option Constants
OPT_CASE_SENSITIVE = 1
OPT_DETECT_PAUSE = 2
OPT_GRAMMAR_ANALYSIS = 3
OPT_MEM_BUFFER = 4
OPT_PRONUNC_QUOTATION = 5
OPT_TAG_STYLE = 6
OPT_PREPROCESS_EMAIL = 11

# Available voices
VOICES = {
	"br1": "DeltaTalk - Marcelo (16 kHz)",
	"br2": "DeltaTalk - Paula (22 kHz)",
	"br3": "DeltaTalk - José (22 kHz)"
}

VOICE_MAP = {
	"br1": 0,  # Marcelo
	"br3": 1,  # José
	"br2": 2   # Paula
}

# Multiplier adjusted to convert values correctly
DT_MULTIPLIER = 20 / 100  # 100 (NVDA) → 20 (DeltaTalk), mínimo 1

# Mapping of accented uppercase characters to lowercase
ACCENT_CHARS = {
	'É': 'É Agudo!', 'é': 'é Agudo!', 'Ó': 'Ó Agudo!', 'ó': 'ó Agudo!',
}

def normalize_for_spelling(text):
	"""Normalize text for spelling: accented uppercase → lowercase."""
	return ''.join(ACCENT_CHARS.get(c, c) for c in text)

# DeltaTalk configuration options
"""We can implement the DLL's internal options here."""

def convert_nvda_to_dt(value):
	"""Converts a value from the NVDA scale (0-100) to the DeltaTalk scale (1-20)."""
	return max(1, min(20, int(value * DT_MULTIPLIER)))

class SynthDriver(SynthDriverBase):
	"""DeltaTalk Synthesizer driver for NVDA."""
	name = "deltatalk"
	description = _("MicroPower DeltaTalk TTS")
	language = "pt-BR"

	supportedSettings = [
		SynthDriver.VoiceSetting(),
		SynthDriver.RateSetting(),
		SynthDriver.PitchSetting(),
		SynthDriver.VolumeSetting(),
	]

	supportedCommands = {
		IndexCommand,
		RateCommand,
		PitchCommand,
		VolumeCommand,
		CharacterModeCommand,
	}

	supportedNotifications = {synthIndexReached, synthDoneSpeaking}

	@classmethod
	def check(cls):
		addon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deltatalk")
		dll_path = os.path.join(addon_path, "Dtalk32.dll")
		log.debug(_("Checking the path: {path}").format(path=dll_path))
		if not os.path.isfile(dll_path):
			log.debug(_("Dtalk32.dll not found"))
			return False
		try:
			ctypes.WinDLL(dll_path)
			log.debug(_("Dtalk32.dll loaded successfully"))
			return True
		except Exception as e:
			log.debug(_("Failed to load DLL: {error}").format(error=e))
			return False

	def __init__(self):
		super(SynthDriver, self).__init__()
		self._rate = 50
		self._pitch = 50
		self._volume = 100
		self._voice = "br1"
		self._lastIndex = 0
		self.instancia = None
		self._nvwave_player = None
		self._audio_thread = None
		self._audio_queue = queue.Queue()
		self._audio_thread_running = False
		self._audio_lock = threading.Lock()
		self._is_speaking = False  # Status to track if the DLL is busy
		self._dll_lock = threading.Lock()  # Lock for DLL calls

		# Add-on path
		addon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deltatalk")
		dll_path = os.path.join(addon_path, "Dtalk32.dll")

		if not os.path.isfile(dll_path):
			log.error(_("DLL not found in: {path}").format(path=dll_path))
			raise RuntimeError(_("DeltaTalk DLL not found. Check the installation of the add-on."))

		try:
			self.dt = ctypes.WinDLL(dll_path)
			log.debug(_("DLL loaded successfully"))
		except Exception as e:
			log.error(_("Error loading DeltaTalk DLL in {path}: {error}").format(path=dll_path, error=e))
			self.dt = None
			raise RuntimeError(_("Failed to load DLL Dtalk32.dll: {error}").format(error=e))

		if not self._initialize_tts():
			raise RuntimeError(_("DeltaTalk synthesizer failed to initialize"))

		# Activate symbol dictionary
		try:
			self._ensure_symbol_dictionary_active()
		except Exception as e:
			log.error(_("Error managing symbol dictionary: {error}").format(error=e))

		# Configure nvwave after TTS initialization
		if self.instancia:
			self._setup_nvwave()
			self._start_audio_thread()

	def _initialize_tts(self):
		if not self.dt:
			log.error(_("Attempt to initialize TTS without the DLL loaded."))
			return False
		try:
			log.debug(_("Starting TTS initialization"))
			self.instancia = self.dt.TTSENG_Init(False, None, DSP_MODES["MULTIMEDIA"])
			if self.instancia <= 0:
				log.error(_("Error initializing TTS: {error}, error code: {code} ({message})").format(
					error=ERROR_CODES.get(self.instancia, {"friendly": _("Unknown error")})["friendly"], code=self.instancia, message=ERROR_CODES.get(self.instancia, {"literal": _("Unknown error")})["literal"]))
				self.instancia = None
				return False
			log.debug(_("DeltaTalk initialized. Instance: {instance}").format(instance=self.instancia))
			self._apply_settings()
			return True
		except Exception as e:
			log.error(_("Error initializing TTS: {error}").format(error=e))
			self.instancia = None
			return False

	def _ensure_symbol_dictionary_active(self):
		"""Ensures that the DeltaTalk symbol dictionary is active when the synthesizer is selected."""
		try:
			current_dictionaries = config.conf["speech"].get("symbolDictionaries", [])
			if "deltatalk" not in current_dictionaries:
				new_dictionaries = current_dictionaries[:] + ["deltatalk"]
				config.conf["speech"]["symbolDictionaries"] = new_dictionaries
				log.debug(_("DeltaTalk symbol dictionary automatically activated"))
			else:
				log.debug(_("DeltaTalk symbol dictionary already active"))
		except Exception as e:
			log.error(_("Error managing symbol dictionary: {error}").format(error=e))

	def _get_voice_sample_rate(self):
		"""Returns the sample rate based on the selected voice."""
		return 16000 if self._voice == "br1" else 22050

	def _setup_nvwave(self):
		"""Configures nvwave for audio playback."""
		try:
			sample_rate = self._get_voice_sample_rate()
			channels = 1
			bits_per_sample = 16
			output_device = config.conf["audio"]["outputDevice"]
			self._nvwave_player = nvwave.WavePlayer(
				channels=channels,
				samplesPerSec=sample_rate,
				bitsPerSample=bits_per_sample,
				outputDevice=output_device,
			)
			log.debug(_("nvwave configured: {rate}Hz, {channels} channels, {bits} bits, device: {device}").format(
				rate=sample_rate, channels=channels, bits=bits_per_sample, device=output_device))
		except Exception as e:
			log.error(_("Error configuring nvwave: {error}").format(error=e))
			self._nvwave_player = None

	def _start_audio_thread(self):
		"""Starts the audio processing thread."""
		if self._nvwave_player:
			self._audio_thread_running = True
			self._audio_thread = threading.Thread(target=self._audio_worker, daemon=True)
			self._audio_thread.start()
			log.debug(_("Audio thread started"))

	def _audio_worker(self):
		"""Worker thread that processes the audio queue."""
		while self._audio_thread_running:
			try:
				item = self._audio_queue.get(timeout=1.0)
				if item is None:
					break
				text, index, last, pitch = item
				log.debug(_("Processing text in audio worker: {text}, index: {index}").format(text=text, index=index))
				self._generate_and_play_audio(text, index, last, pitch)
				self._audio_queue.task_done()
			except queue.Empty:
				continue
			except Exception as e:
				log.error(_("Error in audio worker: {error}").format(error=e))

	def _generate_and_play_audio(self, text, index=None, last=False, pitch=None):
		"""Generates audio using TTSENG_GenAudioBuffer in multi-block mode and plays via nvwave."""
		self._is_speaking = True
		if pitch is not None:
			new_pitch = pitch
		else:
			new_pitch = self._pitch
		dt_rate = convert_nvda_to_dt(self._rate)
		dt_volume = convert_nvda_to_dt(self._volume)
		dt_pitch = convert_nvda_to_dt(new_pitch)
		with self._dll_lock:
			self.dt.TTSENG_SetMode(self.instancia, dt_rate, dt_volume, dt_pitch)

		def done():
			if index:
				for i in index:
					synthIndexReached.notify(synth=self, index=i)
			if last:
				synthDoneSpeaking.notify(synth=self)

		if not text and last:
			done()
			return

		try:
			buffer_size = 16384
			audio_buffer = ctypes.create_string_buffer(buffer_size)
			encoded_text = text.encode("ansi", errors="replace")
			log.debug(_("Starting multi-block audio generation, text length: {length}").format(length=len(encoded_text)))

			# Start generation with NEW_MULTI_BLOCK
			bytes_written = ctypes.c_int(0)
			result = self.dt.TTSENG_GenAudioBuffer(
				self.instancia,
				c_char_p(encoded_text),
				TTS_GENPCM_NEW_MULTI_BLOCK,
				TTS_GENPCM_16BITS,
				audio_buffer,
				buffer_size,
				ctypes.byref(bytes_written)
			)
			if result != 0:
				log.error(_("Error starting multi-block audio: {error}, error code: {code} ({message})").format(
					error=ERROR_CODES.get(result, {"friendly": _("Unknown error")})["friendly"], code=result, message=ERROR_CODES.get(result, {"literal": _("Unknown error")})["literal"]))
				return

			# Process initial blocks
			if bytes_written.value > 0:
				audio_data = bytes(audio_buffer[:bytes_written.value])
				if not self._is_speaking:
					return
				self._nvwave_player.feed(audio_data)

			# Continue with NEXT_BLOCK until complete
			while True:
				bytes_written.value = 0
				result = self.dt.TTSENG_GenAudioBuffer(
					self.instancia,
					None,
					TTS_GENPCM_NEXT_BLOCK,
					TTS_GENPCM_16BITS,
					audio_buffer,
					buffer_size,
					ctypes.byref(bytes_written)
				)
				if result != 0 and result != TTS_PCM_FINISHED:
					log.error(_("Error processing multi-block audio: {error}, error code: {code} ({message})").format(
						error=ERROR_CODES.get(result, {"friendly": _("Unknown error")})["friendly"], code=result, message=ERROR_CODES.get(result, {"literal": _("Unknown error")})["literal"]))
					self._is_speaking = False
					return

				if bytes_written.value > 0:
					audio_data = bytes(audio_buffer[:bytes_written.value])
					if not self._is_speaking:
						return
					self._nvwave_player.feed(audio_data, onDone=done)
				else:
					done()
				if result == TTS_PCM_FINISHED:
					self._nvwave_player.idle()
					synthDoneSpeaking.notify(synth=self)
					break
		except Exception as e:
			log.error(_("Exception in audio generation: {error}").format(error=e))
			self._is_speaking = False

		finally:
			self._is_speaking = False

	def speak(self, speechSequence):
		if not self.instancia:
			log.error(_("Speech attempt without initialized instance."))
			return

		base_pitch = self._pitch
		pitch = base_pitch
		char_mode = False
		text_list = []
		indexes = []
		for item in speechSequence:
			if isinstance(item, CharacterModeCommand):
				char_mode = item.state
			elif isinstance(item, str):
				text = item.strip()
				if not text:
					continue
				if char_mode:
					for char in text:
						normalized = normalize_for_spelling(char)
						text_list.append(normalized)
				else:
					text_list.append(text)
			elif isinstance(item, IndexCommand):
				indexes.append(item.index)
			elif isinstance(item, PitchCommand):
				if item.newValue == base_pitch:
					self._speak(" ".join(text_list), pitch=pitch)
					text_list = []
				pitch = item.newValue
		# Speak the rest of the text
		text = " ".join(text_list)
		self._speak(text, last=True, index=indexes)

	def _speak(self, text, index=None, last=False, pitch=None):
		self._audio_queue.put((text, index, last, pitch))

	def _apply_settings(self):
		if self.instancia:
			dt_rate = convert_nvda_to_dt(self._rate)
			dt_volume = convert_nvda_to_dt(self._volume)
			dt_pitch = convert_nvda_to_dt(self._pitch)
			with self._dll_lock:
				result = self.dt.TTSENG_SetMode(self.instancia, dt_rate, dt_volume, dt_pitch)
			if result != 0:
				log.error(_("Error when applying settings: {error}, error code: {code} ({message})").format(
					error=ERROR_CODES.get(result, {"friendly": _("Unknown error")})["friendly"], code=result, message=ERROR_CODES.get(result, {"literal": _("Unknown error")})["literal"]))
			else:
				log.debug(_("Settings applied: rate={rate}, volume={volume}, pitch={pitch}").format(
					rate=dt_rate, volume=dt_volume, pitch=dt_pitch))
			if self._voice in VOICE_MAP:
				voice_id = VOICE_MAP[self._voice]
				with self._dll_lock:
					voice_result = self.dt.TTSENG_SetVoice(self.instancia, voice_id, 10)
				if voice_result != 0:
					log.error(_("Error when applying voice: {error}, error code: {code} ({message})").format(
						error=ERROR_CODES.get(voice_result, {"friendly": _("Unknown error")})["friendly"], code=voice_result, message=ERROR_CODES.get(voice_result, {"literal": _("Unknown error")})["literal"]))
				else:
					log.debug(_("Applied voice: {voice} (ID: {id})").format(voice=self._voice, id=voice_id))

	def _get_rate(self):
		return self._rate

	def _set_rate(self, value):
		self._rate = value
		if self.instancia:
			dt_rate = convert_nvda_to_dt(value)
			dt_volume = convert_nvda_to_dt(self._volume)
			dt_pitch = convert_nvda_to_dt(self._pitch)
			with self._dll_lock:
				self.dt.TTSENG_SetMode(self.instancia, dt_rate, dt_volume, dt_pitch)
			log.debug(_("Speed set to {rate} (converted from {original})").format(rate=dt_rate, original=value))

	def _get_pitch(self):
		return self._pitch

	def _set_pitch(self, value):
		self._pitch = value
		if self.instancia:
			dt_rate = convert_nvda_to_dt(self._rate)
			dt_volume = convert_nvda_to_dt(self._volume)
			dt_pitch = convert_nvda_to_dt(value)
			with self._dll_lock:
				self.dt.TTSENG_SetMode(self.instancia, dt_rate, dt_volume, dt_pitch)
			log.debug(_("Pitch set to {pitch} (converted from {original})").format(pitch=dt_pitch, original=value))

	def _get_volume(self):
		return self._volume

	def _set_volume(self, value):
		self._volume = value
		if self.instancia:
			dt_rate = convert_nvda_to_dt(self._rate)
			dt_volume = convert_nvda_to_dt(value)
			dt_pitch = convert_nvda_to_dt(self._pitch)
			with self._dll_lock:
				self.dt.TTSENG_SetMode(self.instancia, dt_rate, dt_volume, dt_pitch)
			log.debug(_("Volume set to {volume} (converted from {original})").format(volume=dt_volume, original=value))

	@property
	def voice(self):
		return self._voice

	@voice.setter
	def voice(self, value):
		if value in VOICES:
			self._voice = value
			if self.instancia:
				voice_id = VOICE_MAP[value]
				with self._dll_lock:
					result = self.dt.TTSENG_SetVoice(self.instancia, voice_id, 10)
				if result != 0:
					log.error(_("Error configuring voice: {error}, error code: {code} ({message})").format(
						error=ERROR_CODES.get(result, {"friendly": _("Unknown error")})["friendly"], code=result, message=ERROR_CODES.get(result, {"literal": _("Unknown error")})["literal"]))
				else:
					log.debug(_("Voice changed to {voice}").format(voice=VOICES[value]))
					self._reconfigure_nvwave_if_needed()

	@property
	def availableVoices(self):
		return {key: VoiceInfo(id=key, displayName=VOICES[key]) for key in VOICES}

	def _reconfigure_nvwave_if_needed(self):
		"""Reconfigures nvwave if settings change (e.g., voice change)."""
		if self._nvwave_player:
			current_rate = self._get_voice_sample_rate()
			if hasattr(self._nvwave_player, 'samplesPerSec') and self._nvwave_player.samplesPerSec != current_rate:
				log.debug(_("Reconfiguring nvwave for new sample rate: {rate}Hz").format(rate=current_rate))
				try:
					self._nvwave_player.close()
				except:
					pass
				self._setup_nvwave()

	def pause(self, switch):
		"""Pauses/resumes playback in both modes."""
		if self.instancia:
			if switch:
				with self._dll_lock:
					self.dt.TTSENG_PauseText(self.instancia)
				log.debug(_("Text paused"))
			else:
				with self._dll_lock:
					self.dt.TTSENG_ResumeText(self.instancia)
				log.debug(_("Text resumed"))
		if self._nvwave_player:
			try:
				self._nvwave_player.pause(switch)
				log.debug(_("nvwave paused") if switch else _("nvwave resumed"))
			except Exception as e:
				log.debug(_("Error pausing/resuming nvwave: {error}").format(error=e))

	def cancel(self):
		"""Cancels playback in both modes."""
		if self.instancia:
			with self._dll_lock:
				self.dt.TTSENG_StopText(self.instancia)
			log.debug(_("Text stopped"))
		with self._audio_lock:
			self._is_speaking = False
			while True:
				try:
					self._audio_queue.get_nowait()
					self._audio_queue.task_done()
				except queue.Empty:
					break
		if self._nvwave_player:
			try:
				self._nvwave_player.stop()
				log.debug(_("nvwave stopped"))
			except Exception as e:
				log.debug(_("Error stopping nvwave: {error}").format(error=e))

	def terminate(self):
		"""Cleans up all resources including nvwave and audio thread."""
		self._audio_thread_running = False
		try:
			self._audio_queue.put(None, timeout=0.5)
		except queue.Full:
			pass
		if self._audio_thread and self._audio_thread.is_alive():
			self._audio_thread.join(timeout=2.0)
			if self._audio_thread.is_alive():
				log.warning(_("Audio thread did not terminate gracefully"))
		if self._nvwave_player:
			try:
				self._nvwave_player.close()
				self._nvwave_player = None
				log.debug(_("nvwave player closed"))
			except Exception as e:
				log.error(_("Error closing nvwave player: {error}").format(error=e))
		if self.instancia:
			try:
				with self._dll_lock:
					self.dt.TTSENG_StopText(self.instancia)
					result = self.dt.TTSENG_Close(self.instancia)
				if result != 0:
					log.error(_("Error when closing: {error}, error code: {code} ({message})").format(
						error=ERROR_CODES.get(result, {"friendly": _("Unknown error")})["friendly"], code=result, message=ERROR_CODES.get(result, {"literal": _("Unknown error")})["literal"]))
				else:
					log.debug(_("DeltaTalk synthesizer successfully closed"))
				del self.dt
			except Exception as e:
				log.error(_("Error closing the synthesizer: {error}").format(error=e))
			finally:
				self.instancia = None
				self.dt = None