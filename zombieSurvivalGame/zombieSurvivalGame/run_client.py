import subprocess
import sys
import os

def check_and_install_dependencies():
    """
    Check if the required packages are installed.
    If not, install them using pip based on requirements.txt.
    """
    req_file = os.path.join(os.path.dirname(__file__), 'requirements.txt')
    if not os.path.exists(req_file):
        print(f"Error: {req_file} not found.")
        sys.exit(1)

    print("Checking dependencies...")
    
    # Try importing pygame-ce (it's imported as pygame)
    try:
        import pygame
        print("Dependencies are already satisfied.")
    except ImportError:
        print("Required dependencies not found. Installing from requirements.txt...")
        try:
            # Run pip install
            subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', req_file])
            print("Dependencies installed successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Error installing dependencies: {e}")
            sys.exit(1)

if __name__ == '__main__':
    # 0. Set up logging first so any crash is captured
    from shared.logger import setup_logging, get_logger
    log_file = setup_logging('game')
    log = get_logger('run_client')
    print(f"Log file: {log_file}\n")

    # 1. Ensure dependencies are present
    check_and_install_dependencies()

    # 2. Run the main game client
    print("Starting the game...\n")
    try:
        from frontend.main import main
        main()
    except Exception:
        log.critical("Game crashed with unhandled exception", exc_info=True)
        print(f"\n[CRASH] See log for details: {log_file}", file=sys.stderr)
        sys.exit(1)

