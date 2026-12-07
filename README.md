Maya Shortcuts
A customizable bar of buttons for your own MEL and Python commands.

Add commands you use often, give each button a label and heading, then arrange and style the bar to fit your Maya workspace.

Install & open the bar
Drag install_MayaShortcuts.py into Maya's viewport to install Maya Shortcuts into your Maya scripts folder, add a shelf launcher, and open the bar.

You can also open the bar anytime from Maya's Script Editor:

import MayaShortcuts
MayaShortcuts.show()
Use the … menu and choose Add a button to the shelf to add or update a launcher on the active Maya shelf. Choose Hotkeys... to open Maya's Hotkey Editor with the bar commands registered.

To open the bar automatically at startup, add this to your userSetup.py:

import maya.cmds as cmds
cmds.evalDeferred("import MayaShortcuts; MayaShortcuts.show()", lowestPriority=True)
Add a button
Press New (or choose … > Pick tool from Maya...).
Click Pick from Maya and then click any Maya menu item, shelf button, or tool, or choose Python / MEL and enter a command yourself.
Set its label, heading, colour and optional tooltip.
Use Test to run the command before saving it.
A Python button runs in Maya's Python environment. A MEL button runs through maya.mel.eval. The bar reports success or the error message beneath the buttons.

Arrange and edit
Left-click a button to run it.
Drag buttons to rearrange them; headings can be collapsed and moved.
Right-click a button to edit, duplicate, recolour, move it to a heading, or remove it.
Use the options menu to choose 1–4 columns, show or hide headings, export or import a bar, open the settings folder, or restore the empty starting bar.
Panel options
Overlay: show the bar in a borderless window over Maya, with a clear or tinted background.
Fade mode: fade a floating bar out when the cursor leaves it, and bring it back when the cursor hovers over it.
Open at cursor: place a floating bar near the mouse when it opens.
Raise a panel that is already open: a button that opens one Maya workspace panel can remember and raise that panel on later presses.
Hotkeys
Open the bar, choose … > Hotkeys..., then in Maya's Hotkey Editor select Custom Scripts > Maya Shortcuts. Assign a key to MayaShortcutsShowHide to show or hide the bar, or to MayaShortcutsOverlay to switch overlay mode.

Your settings
Your shortcuts and panel settings live in your Maya preferences under MayaShortcuts_prefs. Use Export my bar and Import a bar to back up or transfer the buttons.

For a quick state report, run import MayaShortcuts; MayaShortcuts.diagnose().

© 2026 Maya Shortcuts
