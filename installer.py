import sys
import os
import subprocess


"""
1. Retrieval
"""


def retreive_venv_path():
    return os.getenv("VIRTUAL_ENV")

def retreive_activate_script_path():
    return os.getenv("ACTIVATE_SCRIPT")

def retreive_python_executable_path():
    return os.getenv("PYTHON_EXECUTABLE")


RESET = "\033[0m"
BOLD = "\033[1m"
WHITE = "\033[97m"
YELLOW = "\033[93m"
RED = "\033[91m"
GREEN = "\033[92m"
CYAN = "\033[96m"


def stylize(message, color=WHITE, bold=False):
    prefix = BOLD if bold else ""
    return f"{prefix}{color}{message}{RESET}"


PACKAGE_NAME_ALIASES = {
    "slack_bolt": "slack-bolt",
    "dotenv": "python-dotenv",
    "PIL": "Pillow",
    "cv2": "opencv-python",
    "yaml": "PyYAML",
    "sklearn": "scikit-learn",
    "Crypto": "pycryptodome",
    "bs4": "beautifulsoup4",
}


def normalize_package_name(package_name):
    cleaned_name = package_name.strip().strip("'\"")
    return PACKAGE_NAME_ALIASES.get(cleaned_name, cleaned_name)


def get_venv_python_executable(venv_path=None):
    if not venv_path:
        venv_path = retreive_venv_path()

    if not venv_path:
        venv_path = get_local_venv_path()

    if venv_path:
        if os.name == "nt":
            return os.path.join(venv_path, "Scripts", "python.exe")
        return os.path.join(venv_path, "bin", "python")

    return retreive_python_executable_path() or sys.executable


def get_local_venv_path():
    local_venv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "env")
    if os.path.exists(local_venv_path):
        return local_venv_path
    return None


def get_local_venv_python_executable():
    local_venv_path = get_local_venv_path()
    if local_venv_path:
        return identify_venv_python_executable(local_venv_path)
    return get_venv_python_executable()


def parse_missing_module_from_output(output_text):
    if not output_text:
        return None

    markers = ["No module named", "ModuleNotFoundError:"]
    for marker in markers:
        marker_index = output_text.rfind(marker)
        if marker_index == -1:
            continue

        line_break_index = output_text.find("\n", marker_index)
        line_text = output_text[marker_index:] if line_break_index == -1 else output_text[marker_index:line_break_index]

        if "No module named" in line_text:
            fragment = line_text.split("No module named", 1)[1].strip()
            fragment = fragment.strip(":").strip()
            fragment = fragment.strip("\"'")

            if "." in fragment:
                fragment = fragment.split(".", 1)[0].strip()

            if fragment:
                return fragment

        if "ModuleNotFoundError:" in line_text and "No module named" in line_text:
            fragment = line_text.split("No module named", 1)[1].strip().strip(":").strip().strip("\"'")
            if "." in fragment:
                fragment = fragment.split(".", 1)[0].strip()
            if fragment:
                return fragment

    return None


def extract_problematic_package_from_pip_output(output_text):
    if not output_text:
        return None

    last_collected_package = None
    for raw_line in output_text.splitlines():
        line = raw_line.strip()

        if line.startswith("Collecting "):
            package_fragment = line.split("Collecting ", 1)[1].strip()
            package_fragment = package_fragment.split(" ", 1)[0].strip()
            package_fragment = package_fragment.split("(", 1)[0].strip()
            if package_fragment:
                last_collected_package = normalize_package_name(package_fragment)

        if "Could not build wheels for" in line:
            package_fragment = line.rsplit("for", 1)[1].strip().strip(".")
            if package_fragment:
                return normalize_package_name(package_fragment)

        if "Failed to build" in line:
            package_fragment = line.split("Failed to build", 1)[1].strip().strip(":")
            if package_fragment:
                return normalize_package_name(package_fragment)

        if "Preparing metadata" in line and "for" in line:
            package_fragment = line.rsplit("for", 1)[1].strip().strip("...")
            if package_fragment:
                last_collected_package = normalize_package_name(package_fragment)

    if last_collected_package and any(keyword in output_text.lower() for keyword in ["metadata-generation-failed", "subprocess-exited-with-error", "error:"]):
        return last_collected_package

    return None


def is_package_not_found_output(output_text):
    if not output_text:
        return False

    lowered_output = output_text.lower()
    return (
        "could not find a version that satisfies the requirement" in lowered_output
        or "no matching distribution found for" in lowered_output
        or "no module named" in lowered_output
    )


def running_in_ci():
    """True on CI services (GitHub Actions, GitLab, ... set CI), where nobody can answer."""
    return os.getenv("CI", "").strip().lower() not in ("", "0", "false", "no")


def prompt_for_package_name(failed_name):
    """Ask for a pip package name. Returns None when nobody can answer (CI, closed input)."""
    normalized_name = normalize_package_name(failed_name)
    if running_in_ci():
        cli_error(f"Unable to resolve {failed_name}; not asking for a package name in CI.")
        return None
    print(stylize(f"[INPUT] Unable to resolve {failed_name}", YELLOW, bold=True))
    print(stylize(f"[INPUT] Suggested pip package: {normalized_name}", CYAN, bold=True))
    print(stylize("[INPUT] Enter a pip package name to install, or press Enter to accept the suggested name.", WHITE))
    try:
        user_value = input("Package name: ").strip()
    except EOFError:
        print()
        cli_error(f"Unable to resolve {failed_name}, and no answer could be read.")
        return None
    if user_value:
        return user_value
    return normalized_name


def run_pip_install(package_name, python_executable=None):
    python_executable = python_executable or get_venv_python_executable()
    process = subprocess.run(
        [python_executable, "-m", "pip", "install", package_name],
        capture_output=True,
        text=True,
    )

    if process.stdout:
        print(process.stdout, end="")
    if process.stderr:
        print(process.stderr, end="")

    combined_output = (process.stdout or "") + "\n" + (process.stderr or "")
    return process.returncode == 0, combined_output


def run_pip_install_requirements(python_executable=None):
    python_executable = python_executable or get_venv_python_executable()
    process = subprocess.run(
        [python_executable, "-m", "pip", "install", "-r", "requirements.txt"],
        capture_output=True,
        text=True,
    )

    if process.stdout:
        print(process.stdout, end="")
    if process.stderr:
        print(process.stderr, end="")

    combined_output = (process.stdout or "") + "\n" + (process.stderr or "")
    return process.returncode == 0, combined_output


def install_package_with_user_retry(package_name, python_executable=None):
    current_name = normalize_package_name(package_name)
    python_executable = python_executable or get_venv_python_executable()
    tried_names = set()

    while True:
        if current_name in tried_names:
            cli_error(f"{stylize(current_name, CYAN, bold=True)} was already tried and not found. Stopping.")
            return None
        tried_names.add(current_name)
        cli_step(f"Installing package {stylize(current_name, CYAN, bold=True)}")
        success, output_text = run_pip_install(current_name, python_executable)

        if success:
            cli_ok(f"Successfully installed {stylize(current_name, CYAN, bold=True)}")
            return current_name

        if is_package_not_found_output(output_text):
            cli_warn(f"Package {stylize(current_name, CYAN, bold=True)} was not found")
            current_name = prompt_for_package_name(current_name)
            if current_name is None:
                return None
            continue

        cli_error(f"Failed to install {stylize(current_name, CYAN, bold=True)}")
        print(output_text, end="" if output_text.endswith("\n") else "\n")
        return None


def cli_banner():
    print(stylize("\n" + "=" * 60, WHITE, bold=True))
    print(stylize("AI Mediator Developer Playground | Installer", WHITE, bold=True))
    print(stylize("=" * 60, WHITE, bold=True))

def cli_step(message):
    print(stylize(f"\n[INFO] {message}", WHITE))

def cli_ok(message):
    print(stylize(f"[OK] {message}", GREEN, bold=True))

def cli_warn(message):
    print(stylize(f"[WARN] {message}", YELLOW, bold=True))

def cli_error(message):
    print(stylize(f"[ERROR] {message}", RED, bold=True))


"""
2. Package Installation
"""


def install_package(package_name):
    """
    Installs a Python package using pip.

    Args:
        package_name (str): The name of the package to install.
    """
    try:
        python_executable = get_local_venv_python_executable()
        install_package_with_user_retry(package_name, python_executable)
    except subprocess.CalledProcessError as e:
        cli_error(f"Failed to install {package_name}. Error: {e}")

def check_requirements_txt_exists():
    return os.path.exists("requirements.txt")

def install_packages_from_requirements():
    if not check_requirements_txt_exists():
        cli_warn("requirements.txt not found. Skipping bulk installation.")
        return None
    python_executable = get_local_venv_python_executable()
    retry_packages = set()

    for attempt in range(1, 4):
        cli_step(f"Installing dependencies from requirements.txt (attempt {attempt}/3)")
        success, output_text = run_pip_install_requirements(python_executable)

        if success:
            cli_ok("Successfully installed packages from requirements.txt.")
            return True

        problem_package = extract_problematic_package_from_pip_output(output_text)
        if problem_package and problem_package not in retry_packages:
            retry_packages.add(problem_package)
            cli_warn(f"Detected failing package {stylize(problem_package, CYAN, bold=True)}")
            cli_step(f"Trying to install {stylize(problem_package, CYAN, bold=True)} directly")
            install_package_with_user_retry(problem_package, python_executable)
            continue

        if "numpy" in output_text.lower() and "numpy" not in retry_packages:
            retry_packages.add("numpy")
            cli_warn(f"Detected failing package {stylize('numpy', CYAN, bold=True)}")
            cli_step(f"Trying to install {stylize('numpy', CYAN, bold=True)} directly")
            install_package_with_user_retry("numpy", python_executable)
            continue

        cli_error("Failed to install packages from requirements.txt")
        return False

    cli_error("Failed to install packages from requirements.txt after multiple attempts")
    return False

def try_run():
    """
    Runs main.py to validate the setup. Returns ("ok", None), ("missing", module name)
    when a module is missing, or ("error", None) when main.py fails for another reason.
    Without a main.py there is nothing to validate: ("ok", None).
    """
    if not os.path.exists("main.py"):
        cli_warn("No main.py in this folder; skipping the validation run.")
        return "ok", None
    try:
        cli_step("Validating project by running main.py")
        result = subprocess.run([get_local_venv_python_executable(), "main.py"], capture_output=True, text=True)

        if result.returncode == 0:
            cli_ok("main.py completed successfully.")
            return "ok", None

        combined_output = (result.stdout or "") + "\n" + (result.stderr or "")
        package_name = parse_missing_module_from_output(combined_output)

        if package_name:
            cli_warn(f"Missing module detected: {package_name}")
            return "missing", package_name

        cli_error("Error occurred while running main.py")
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr)
        return "error", None
    except Exception as e:
        cli_error(f"Unexpected error occurred: {e}")
        return "error", None

def package_missing():
    """
    Runs main.py. Returns (True, module) if a module is missing, (False, None) if
    main.py ran, and (None, None) if main.py failed for another reason.
    """
    status, missing_package = try_run()
    if status == "missing":
        return True, missing_package
    if status == "error":
        return None, None
    return False, None

def install_dotenv():
    """
    Installs the python-dotenv package.
    """
    package_name = "python-dotenv"
    install_package(package_name)


"""
3. Virtual Environment and dotenv Handling
"""


def locate_dir():
    """
    Locates the directory of the current script.
    """
    return os.path.dirname(os.path.abspath(__file__))

def create_env():
    """
    Creates a virtual (venv) environment in the current file directory.
    """
    directory = locate_dir()
    venv_name = "env"
    venv_path = os.path.join(directory, venv_name)

    if not os.path.exists(venv_path):
        cli_step(f"Creating virtual environment at: {venv_path}")
        subprocess.check_call([sys.executable, "-m", "venv", venv_path])
        cli_ok("Virtual environment created.")
    else:
        cli_ok(f"Virtual environment already exists at: {venv_path}")

    return venv_path

def check_activation_script_exists(venv_path):
    return os.path.exists(os.path.join(venv_path, "Scripts", "activate.bat")) or os.path.exists(os.path.join(venv_path, "bin", "activate"))

def write_dotenv_key(dotenv_path, key, value):
    """Set KEY=value in the .env file: replace an existing KEY line, keep every other line."""
    lines = []
    if os.path.exists(dotenv_path):
        # surrogateescape: lines written by older versions in the Windows code page
        # (e.g. cp1254) are kept byte-for-byte instead of crashing the decode
        with open(dotenv_path, "r", encoding="utf-8", errors="surrogateescape") as existing_file:
            lines = existing_file.read().splitlines()
    kept = [line for line in lines if not line.startswith(f"{key}=")]
    kept.append(f"{key}={value}")
    with open(dotenv_path, "w", encoding="utf-8", errors="surrogateescape") as f:
        f.write("\n".join(kept) + "\n")


def add_env_to_dotenv(venv_path):
    """
    Adds the virtual environment path to a .env file in the current directory.
    """
    dotenv_path = os.path.join(locate_dir(), ".env")
    cli_step("Writing VIRTUAL_ENV to .env")
    write_dotenv_key(dotenv_path, "VIRTUAL_ENV", venv_path)
    cli_ok("VIRTUAL_ENV saved.")

def identify_activate_script_path(venv_path):
    """
    Identifies the path to the activation script of the virtual environment.

    Args:
        venv_path (str): The path to the virtual environment.

    Returns:
        str: The path to the activation script.
    """
    if os.name == "nt":
        return os.path.join(venv_path, "Scripts", "activate.bat")
    else:
        return os.path.join(venv_path, "bin", "activate")


def add_activate_script_to_dotenv(venv_path):
    """
    Adds the path to the activation script of the virtual environment to a .env file in the current directory.

    Args:
        venv_path (str): The path to the virtual environment.
    """
    activate_script_path = identify_activate_script_path(venv_path)
    dotenv_path = os.path.join(locate_dir(), ".env")
    cli_step("Writing ACTIVATE_SCRIPT to .env")
    write_dotenv_key(dotenv_path, "ACTIVATE_SCRIPT", activate_script_path)
    cli_ok("ACTIVATE_SCRIPT saved.")

def identify_venv_python_executable(venv_path):
    """
    Identifies the path to the Python executable of the virtual environment.

    Args:
        venv_path (str): The path to the virtual environment.

    Returns:
        str: The path to the Python executable.
    """
    if os.name == "nt":
        return os.path.join(venv_path, "Scripts", "python.exe")
    else:
        return os.path.join(venv_path, "bin", "python")
    
def add_python_executable_to_dotenv(venv_path):
    """
    Adds the path to the Python executable of the virtual environment to a .env file in the current directory.

    Args:
        venv_path (str): The path to the virtual environment.
    """
    python_executable_path = identify_venv_python_executable(venv_path)
    dotenv_path = os.path.join(locate_dir(), ".env")
    cli_step("Writing PYTHON_EXECUTABLE to .env")
    write_dotenv_key(dotenv_path, "PYTHON_EXECUTABLE", python_executable_path)
    cli_ok("PYTHON_EXECUTABLE saved.")

def venv_handling():
    """
    Handles the virtual environment creation and activation.
    """
    cli_step("Preparing virtual environment")
    venv_path = create_env()
    add_env_to_dotenv(venv_path)
    add_activate_script_to_dotenv(venv_path)
    add_python_executable_to_dotenv(venv_path)
    cli_ok("Virtual environment setup complete.")

def check_and_install_dotenv():
    """
    Checks if the python-dotenv package is installed, and installs it if not.
    """
    check = subprocess.run(
        [get_local_venv_python_executable(), "-c", "import dotenv"],
        capture_output=True,
        text=True,
    )
    if check.returncode == 0:
        cli_ok("python-dotenv is already installed.")
    else:
        cli_warn("python-dotenv is not installed. Installing now.")
        install_dotenv()

def installation_handling():
    """
    Handles the installation of required packages.
    """
    cli_step("Starting package installation")
    if check_requirements_txt_exists():
        install_packages_from_requirements()

    attempted = set()
    missing_result = package_missing()
    while missing_result[0]:
        missing_package = missing_result[1]
        if missing_package in attempted:
            cli_error(f"{stylize(missing_package, CYAN, bold=True)} is still missing after an install attempt. Stopping.")
            return False
        attempted.add(missing_package)
        cli_step(f"Resolving missing dependency: {missing_package}")
        install_package_with_user_retry(missing_package, get_local_venv_python_executable())
        missing_result = package_missing()

    if missing_result[0] is None:
        cli_error("main.py failed; see the output above.")
        return False
    cli_ok("Package installation phase complete.")
    return True


def main():
    """
    Main function to handle the installation process.
    """
    cli_banner()
    cli_step("Starting setup")
    venv_handling()
    check_and_install_dotenv()
    if not installation_handling():
        cli_error("Setup did not finish. Fix the package above, then run the installer again.")
        print("=" * 60 + "\n")
        return 1
    cli_ok("Setup finished successfully.")
    print("=" * 60 + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())