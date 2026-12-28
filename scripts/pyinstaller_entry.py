"""PyInstaller entry point so package relative imports work in frozen builds."""

from keyboards_as_gamepads.gui import main

if __name__ == "__main__":
    main()
