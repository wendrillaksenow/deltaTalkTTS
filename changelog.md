- The main new feature in this version is compatibility with the new 64-bit version of NVDA.

    - Since the original engine (Dtalk32.dll) is 32-bit and cannot be recompiled, the driver has been split. Now, a "bridge" (proxy) runs in NVDA's 64-bit main process and communicates with the full logic, which remains in a 32-bit subprocess.
    - Within the 32-bit subprocess, virtually all "log.debug" and "log.error" messages have been removed (the synthDriverHost32 environment is more restricted than that of the full NVDA). In practice, this makes it harder to diagnose problems that occur specifically within that subprocess, since fewer details are recorded in the NVDA log. However, this is a measure we have adopted temporarily while we explore safe ways to reintroduce them.

- The keyboard shortcut for "Virtual Vision Mode" has changed from "NVDA+Shift+V" to "NVDA+Control+Shift+V" to avoid conflicts with the "Vision Assistant Pro" add-on.