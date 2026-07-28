# globalPlugins/deltaTalkSettings.py
# DeltaTalk settings as GlobalPlugin for NVDA
# A part of the deltaTalkTTS driver for NVDA (Non Visual Desktop Access)
# Copyright (C) 1997-2001 Denis R. Costa <denis@micropower.ai> & MicroPower Software <www.micropower.ai>
# Copyright (C) 2024-2025 Patrick Barboza <patrickbarboza774@gmail.com> & Wendrill Aksenow Brandão <wendrillaksenow@gmail.com>
# This file is covered by the GNU General Public License.
# See the file COPYING for more details.

import globalPluginHandler
import gui
from gui import guiHelper, nvdaControls
import wx
import config
from logHandler import log
import addonHandler
from synthDriverHandler import getSynth
from .virtualVision import VirtualVisionSettingsDialog

addonHandler.initTranslation()

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		# Register the DeltaTalk settings panel
		gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(DeltaTalkSettingsPanel)

	def terminate(self):
		# Remove the settings panel on shutdown
		gui.settingsDialogs.NVDASettingsDialog.categoryClasses.remove(DeltaTalkSettingsPanel)
		super().terminate()

class DeltaTalkSettingsPanel(gui.settingsDialogs.SettingsPanel):
	title = _("DeltaTalk")

	def makeSettings(self, settingsSizer):
		sHelper = gui.guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		self.virtualVisionButton = sHelper.addItem(wx.Button(self, label=_("&Virtual Vision Mode...")))
		self.virtualVisionButton.Bind(wx.EVT_BUTTON, self.onVirtualVisionSettings)

	def onVirtualVisionSettings(self, event):
		try:
			dialog = VirtualVisionSettingsDialog(self)
			dialog.ShowModal()
			dialog.Destroy()
		except RuntimeError:
			# The message has already been displayed in the VirtualVisionSettingsDialog
			pass

	def onSave(self):
		pass

