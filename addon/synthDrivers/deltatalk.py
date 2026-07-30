# synthDrivers/deltatalk.py
# 64-bit DeltaTalk driver that uses synthDriverHost32
# Copyright (C) 2025 Migrated to synthDriverHost32
# This file is covered by the GNU General Public License.
# See the file COPYING for more details.

import os
import config
from _bridge.clients.synthDriverHost32.synthDriver import SynthDriverProxy32
from _bridge.clients.synthDriverHost32 import launcher
import sys

HAS_SYNTHDRIVER_HOST32 = (
	hasattr(launcher, "isSynthDriverHost32RuntimeAvailable")
	and launcher.isSynthDriverHost32RuntimeAvailable()
)

if HAS_SYNTHDRIVER_HOST32:
	# Import from the 32-bit driver to retrieve metadata
	sys.path.insert(0, os.path.join(os.path.dirname(__file__), "_synthDrivers32"))
	try:
		import deltatalk as DeltaTalk32
	except ImportError:
		DeltaTalk32 = None

	class SynthDriver(SynthDriverProxy32):
		name = "deltatalk"
		description = _("MicroPower DeltaTalk TTS")
		language = "pt-BR"
		synthDriver32Path = os.path.join(os.path.dirname(__file__), "_synthDrivers32")
		synthDriver32Name = "deltatalk"

		# Attempt to retrieve metadata from the 32-bit driver
		if DeltaTalk32 and hasattr(DeltaTalk32, 'SynthDriver'):
			supportedSettings = DeltaTalk32.SynthDriver.supportedSettings
			supportedCommands = DeltaTalk32.SynthDriver.supportedCommands
			supportedNotifications = DeltaTalk32.SynthDriver.supportedNotifications
		else:
			# Fallback: basic metadata
			from synthDriverHandler import SynthDriver as SynthDriverBase, synthIndexReached, synthDoneSpeaking
			from speech.commands import IndexCommand, PitchCommand, CharacterModeCommand
			supportedSettings = (
				SynthDriverBase.VoiceSetting(),
				SynthDriverBase.RateSetting(),
				SynthDriverBase.PitchSetting(),
				SynthDriverBase.VolumeSetting(),
			)
			supportedCommands = {IndexCommand, PitchCommand, CharacterModeCommand}
			supportedNotifications = {synthIndexReached, synthDoneSpeaking}

		@classmethod
		def check(cls):
			return super().check()

		def __init__(self):
			super().__init__()
			# Activate symbol dictionary
			try:
				self._ensure_symbol_dictionary_active()
			except Exception:
				pass

		def _ensure_symbol_dictionary_active(self):
			"""Ensures that DeltaTalk symbol dictionary is active when synthesizer is selected."""
			try:
				current_dictionaries = config.conf["speech"].get("symbolDictionaries", [])
				if "deltatalk" not in current_dictionaries:
					new_dictionaries = current_dictionaries[:] + ["deltatalk"]
					config.conf["speech"]["symbolDictionaries"] = new_dictionaries
			except Exception:
				pass

else:
	# synthDriverHost32 not available - driver don't work
	from synthDriverHandler import SynthDriver as SynthDriverBase

	class SynthDriver(SynthDriverBase):
		name = "deltatalk"
		description = _("MicroPower DeltaTalk TTS")

		@classmethod
		def check(cls):
			return False  # Not available without synthDriverHost32
