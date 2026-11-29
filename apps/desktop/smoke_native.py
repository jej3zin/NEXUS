"""Exercise the packaged Foundation desktop through its native WebDriver."""

import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.options import ArgOptions
from selenium.webdriver.support import expected_conditions as conditions
from selenium.webdriver.support.ui import WebDriverWait


@contextmanager
def service(command, cwd, environment):
    with subprocess.Popen(command, cwd=cwd, env=environment) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def wait_for_service(url, process):
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited with status {process.returncode}")
        try:
            with opener.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except URLError:
            time.sleep(0.1)
    raise RuntimeError(f"Service did not become ready at {url}")


def main():
    desktop = Path(__file__).resolve().parent
    backend = desktop.parent / "backend"
    application = Path(sys.argv[1]).resolve(strict=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        driver_port = listener.getsockname()[1]
    driver_url = f"http://127.0.0.1:{driver_port}"

    with TemporaryDirectory() as data, ExitStack() as stack:
        environment = dict(os.environ, XDG_DATA_HOME=data, GDK_BACKEND="x11")
        api = stack.enter_context(service(
            [sys.executable, "-m", "uvicorn", "nexus.main:app", "--host", "127.0.0.1", "--port", "8765"],
            backend,
            environment,
        ))
        token_file = Path(data) / "nexus/foundation/api-token"
        deadline = time.monotonic() + 20
        while not token_file.exists():
            if api.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Foundation backend failed to initialize")
            time.sleep(0.1)

        driver = stack.enter_context(service(
            ["tauri-driver", "--port", str(driver_port)], desktop, environment,
        ))
        wait_for_service(driver_url + "/status", driver)
        options = ArgOptions()
        options.set_capability("browserName", "wry")
        options.set_capability("tauri:options", {"application": str(application)})
        browser = webdriver.Remote(command_executor=driver_url, options=options)
        stack.callback(browser.quit)
        wait = WebDriverWait(browser, 20)

        health = (By.XPATH, "//section[h2='Backend local']//*[@role='status']")
        health_button = (By.XPATH, "//button[normalize-space()='Verificar conexão']")
        wait.until(conditions.element_to_be_clickable(health_button)).click()
        wait.until(conditions.text_to_be_present_in_element(health, "Operacional"))

        plugins_button = (By.XPATH, "//button[normalize-space()='Atualizar plugins']")
        wait.until(conditions.element_to_be_clickable(plugins_button)).click()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Integrações']//p[contains(., 'memory-search') and contains(., 'Desativado')]",
        )))
        print("Native Tauri health and plugin listing passed")


if __name__ == "__main__":
    main()
