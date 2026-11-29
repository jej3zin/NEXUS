"""Exercise the packaged Foundation desktop through its native WebDriver."""

from base64 import b64decode
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import ProxyHandler, Request, build_opener

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.options import ArgOptions
from selenium.webdriver.support import expected_conditions as conditions
from selenium.webdriver.support.ui import Select, WebDriverWait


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
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"WebDriver exited with status {process.returncode} before responding at {url}"
            ) from last_error
        try:
            with opener.open(url, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError as error:
            # The proxy can accept connections before WebKitWebDriver is ready.
            last_error = error
        time.sleep(0.1)
    raise RuntimeError(f"WebDriver did not become ready at {url} within 20 seconds") from last_error


def main():
    desktop = Path(__file__).resolve().parent
    backend = desktop.parent / "backend"
    application = Path(sys.argv[1]).resolve(strict=True)
    with socket.socket() as proxy_socket, socket.socket() as native_socket:
        proxy_socket.bind(("127.0.0.1", 0))
        native_socket.bind(("127.0.0.1", 0))
        driver_port = proxy_socket.getsockname()[1]
        native_port = native_socket.getsockname()[1]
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
            ["tauri-driver", "--port", str(driver_port), "--native-port", str(native_port)],
            desktop,
            environment,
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
        diagnostics_button = (By.XPATH, "//button[normalize-space()='Consultar diagnóstico Linux']")
        wait.until(conditions.element_to_be_clickable(diagnostics_button)).click()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//section[h2='Diagnóstico Linux']//dt[.='Banco SQLite']/following-sibling::dd[1]",
        ), "Presente"))
        print("Native Tauri health, plugin listing and Linux diagnostics passed")

        backtest_button = (By.XPATH, "//button[normalize-space()='Avaliar previsões anteriores']")
        wait.until(conditions.element_to_be_clickable(backtest_button)).click()
        backtest_output = (By.XPATH, "//section[h2='Cognição e evidências']/pre")
        wait.until(conditions.text_to_be_present_in_element(backtest_output, "abstain"))
        print("Native Tauri predictive backtest passed")

        ideation_goal = (By.XPATH, "//section[h2='Roteiro de ideias']//input")
        wait.until(conditions.element_to_be_clickable(ideation_goal)).send_keys("Organizar notas")
        ideation_button = (By.XPATH, "//button[normalize-space()='Preparar roteiro']")
        wait.until(conditions.element_to_be_clickable(ideation_button)).click()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Roteiro de ideias']//h4[.='Recombinar']",
        )))
        print("Native Tauri ideation worksheet passed")

        style_input = (By.CSS_SELECTOR, "select[aria-label='Estilo de resposta']")
        Select(wait.until(conditions.element_to_be_clickable(style_input))).select_by_value("concise")
        browser.refresh()
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "concise")
        Select(wait.until(conditions.element_to_be_clickable(style_input))).select_by_value("standard")
        browser.refresh()
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "standard")
        print("Native Tauri chat style persistence and reset passed")

        proposal = "//section[h2='Revisão de proposta']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Objetivo da proposta')]/input",
        ))).send_keys("Revisar manual")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Revisão (minutos')]/input",
        ))).send_keys("10")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//button[.='Revisar proposta']",
        ))).click()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, proposal + "//*[@role='status']",
        ), "10 de 30 min"))
        print("Native Tauri autonomy proposal review passed")

        avatar = "//section[h2='Avatar do NEXUS']"
        avatar_select = (By.XPATH, avatar + "//select")
        Select(wait.until(conditions.element_to_be_clickable(avatar_select))).select_by_value("ana")
        browser.refresh()
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "ana")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, avatar + "//button[.='Restaurar avatar padrão']",
        ))).click()
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "spectral")
        print("Native Tauri avatar persistence and reset passed")

        agent_settings = "//section[h2='Configurações — Agentes e áreas']"
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, agent_settings + "//article[h3='Planejamento']//input[@type='checkbox']",
        )))
        print("Native Tauri agent availability loaded")

        local = build_opener(ProxyHandler({}))
        headers = {"Authorization": "Bearer " + token_file.read_text().strip(), "Content-Type": "application/json"}

        def seed(path, payload):
            request = Request("http://127.0.0.1:8765/api/v1/" + path,
                              data=json.dumps(payload).encode(), headers=headers, method="POST")
            with local.open(request, timeout=5) as response:
                return json.load(response)

        for note in ("Nota de teste A", "Nota de teste B"):
            memory_id = seed("memories", {"content": note})["id"]
            seed(f"advanced-memory/records/{memory_id}/entity",
                 {"name": "teste", "provenance": "smoke", "confirmed": True})
        seed("memories", {"content": "Nota isolada"})

        wait.until(conditions.element_to_be_clickable((By.XPATH, "//button[.='Buscar memórias']"))).click()
        wait.until(conditions.element_to_be_clickable((
            By.CSS_SELECTOR, ".memory-node[aria-label='Nota de teste A']",
        ))).click()
        memory_detail = (By.CSS_SELECTOR, ".memory-graph-content")
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste A"))
        wait.until(conditions.text_to_be_present_in_element((
            By.CSS_SELECTOR, ".memory-graph-detail",
        ), "Tema compartilhado: teste"))
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, "//aside[@aria-label='Detalhes da memória']//button[.='Nota de teste B']",
        ))).click()
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste B"))
        print("Native Tauri memory graph navigation passed")

        for heading in ("Prévia de voz local", "Metadados de imagem", "Notas do workspace", "Agenda local"):
            wait.until(conditions.visibility_of_element_located((
                By.XPATH, f"//section/h2[.='{heading}']",
            )))

        voice = "//section[h2='Prévia de voz local']"
        play = browser.find_element(By.XPATH, voice + "//button[.='Ouvir prévia']")
        assert not play.is_enabled(), "Voice preview accepted empty text without a voice"

        image = "//section[h2='Metadados de imagem']"
        fixture = Path(data) / "smoke-image.png"
        fixture.write_bytes(b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aF4cAAAAASUVORK5CYII="
        ))
        picker = browser.find_element(By.XPATH, image + "//input[@type='file']")
        picker.send_keys(str(fixture))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, image + "//*[@role='status']",
        ), "1 × 1 px"))

        wiki = "//section[h2='Notas do workspace']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, wiki + "//label[starts-with(., 'Título')]/input",
        ))).send_keys("Nota do smoke")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, wiki + "//button[.='Salvar nota']",
        ))).click()

        agenda = "//section[h2='Agenda local']"
        browser.find_element(By.XPATH, agenda + "//input[not(@type)]").send_keys("Evento do smoke")
        date_input = browser.find_element(By.XPATH, agenda + "//input[@type='date']")
        browser.execute_script("""
            const input = arguments[0];
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")
                .set.call(input, "2030-05-16");
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
        """, date_input)
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, agenda + "//button[.='Adicionar evento']",
        ))).click()
        browser.refresh()
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, wiki + "//button[.='Nota do smoke']",
        )))
        remove_event = (By.XPATH, agenda + "//button[@aria-label='Remover evento Evento do smoke']")
        wait.until(conditions.element_to_be_clickable(remove_event)).click()
        wait.until(conditions.invisibility_of_element_located(remove_event))

        check_section = "//section[h2='Integridade do banco local']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, check_section + "//button[.='Verificar SQLite']",
        ))).click()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, check_section + "//*[@role='status']",
        ), "verificação rápida do SQLite passou"))

        security = "//section[h2='Guardian — Segurança']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, security + "//label[starts-with(., 'Ação exata')]/input",
        ))).send_keys("guardian.read")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, security + "//button[.='Aplicar filtros']",
        ))).click()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, security + "//p[contains(., 'guardian.read: allow')]",
        )))
        print("Native Tauri voice controls, PNG metadata, notes, agenda, SQLite and audit passed")


if __name__ == "__main__":
    main()
