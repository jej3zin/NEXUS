"""Exercise the packaged Foundation desktop through its native WebDriver."""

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
from selenium.common.exceptions import (
    ElementClickInterceptedException, ElementNotInteractableException, StaleElementReferenceException,
)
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


def wait_for_service(url, process, *, headers=None):
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + 20
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"Service exited with status {process.returncode} before responding at {url}"
            ) from last_error
        try:
            with opener.open(Request(url, headers=headers or {}), timeout=1) as response:
                if response.status == 200:
                    return
        except OSError as error:
            # The proxy can accept connections before WebKitWebDriver is ready.
            last_error = error
        time.sleep(0.1)
    raise RuntimeError(f"Service did not become ready at {url} within 20 seconds") from last_error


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

        authorization = {"Authorization": "Bearer " + token_file.read_text().strip()}
        wait_for_service("http://127.0.0.1:8765/health", api, headers=authorization)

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

        def click(locator):
            # WebKit may consider an off-screen element displayed and enabled.
            # Center it away from the sticky header and wait for a real hit
            # before using the native WebDriver click (never a JS click).
            def interact(driver):
                try:
                    element = driver.find_element(*locator)
                    if not element.is_displayed() or not element.is_enabled():
                        return False
                    ready = driver.execute_script("""
                        const el = arguments[0];
                        el.scrollIntoView({block: "center", inline: "nearest", behavior: "auto"});
                        const rect = el.getBoundingClientRect();
                        const x = rect.left + rect.width / 2;
                        const y = rect.top + rect.height / 2;
                        if (rect.width <= 0 || rect.height <= 0 ||
                            x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return false;
                        const hit = document.elementFromPoint(x, y);
                        return hit === el || el.contains(hit);
                    """, element)
                    if not ready:
                        return False
                    element.click()
                    return True
                except (ElementClickInterceptedException, ElementNotInteractableException, StaleElementReferenceException):
                    return False

            wait.until(interact, message=f"Native click unavailable: {locator!r}")

        def navigate(label):
            click((
                By.CSS_SELECTOR, f".topbar button[aria-label='{label}']",
            ))

        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".core-sphere")))
        composer = (By.CSS_SELECTOR, "textarea[aria-label='Mensagem para o NEXUS']")
        wait.until(conditions.element_to_be_clickable(composer)).send_keys("Rascunho do smoke")
        navigate("Configurações")
        wait.until(conditions.visibility_of_element_located((By.XPATH, "//h1[.='Configurações']")))
        navigate("Início")
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".core-sphere")))
        draft = browser.find_element(*composer)
        assert draft.get_attribute("value") == "Rascunho do smoke"
        draft.clear()
        navigate("Configurações")

        health = (By.XPATH, "//section[h2='Backend local']//*[@role='status']")
        health_button = (By.XPATH, "//button[normalize-space()='Verificar conexão']")
        click(health_button)
        wait.until(conditions.text_to_be_present_in_element(health, "Operacional"))

        plugins_button = (By.XPATH, "//button[normalize-space()='Atualizar plugins']")
        click(plugins_button)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Integrações']//p[contains(., 'memory-search') and contains(., 'Desativado')]",
        )))
        navigate("Monitor")
        diagnostics_button = (By.XPATH, "//button[normalize-space()='Consultar diagnóstico Linux']")
        click(diagnostics_button)
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//section[h2='Diagnóstico Linux']//dt[.='Banco SQLite']/following-sibling::dd[1]",
        ), "Presente"))
        print("Native Tauri health, plugin listing and Linux diagnostics passed")

        navigate("Cognição")
        backtest_button = (By.XPATH, "//button[normalize-space()='Avaliar previsões anteriores']")
        click(backtest_button)
        backtest_output = (By.XPATH, "//section[h2='Cognição e evidências']/pre")
        wait.until(conditions.text_to_be_present_in_element(backtest_output, "abstain"))
        print("Native Tauri predictive backtest passed")

        ideation_goal = (By.XPATH, "//section[h2='Roteiro de ideias']//input")
        wait.until(conditions.element_to_be_clickable(ideation_goal)).send_keys("Organizar notas")
        ideation_button = (By.XPATH, "//button[normalize-space()='Preparar roteiro']")
        click(ideation_button)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Roteiro de ideias']//h4[.='Recombinar']",
        )))
        print("Native Tauri ideation worksheet passed")

        chat_settings = (By.CSS_SELECTOR, ".chat-settings > summary")
        click(chat_settings)
        style_input = (By.CSS_SELECTOR, "select[aria-label='Estilo de resposta']")
        Select(wait.until(conditions.element_to_be_clickable(style_input))).select_by_value("concise")
        browser.refresh()
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "concise")
        click(chat_settings)
        Select(wait.until(conditions.element_to_be_clickable(style_input))).select_by_value("standard")
        browser.refresh()
        wait.until(lambda driver: driver.find_element(*style_input).get_attribute("value") == "standard")
        print("Native Tauri chat style persistence and reset passed")

        navigate("Tarefas")
        proposal = "//section[h2='Revisão de proposta']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Objetivo da proposta')]/input",
        ))).send_keys("Revisar manual")
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, proposal + "//label[starts-with(., 'Revisão (minutos')]/input",
        ))).send_keys("10")
        click((
            By.XPATH, proposal + "//button[.='Revisar proposta']",
        ))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, proposal + "//*[@role='status']",
        ), "10 de 30 min"))
        print("Native Tauri autonomy proposal review passed")

        navigate("Configurações")
        avatar = "//section[h2='Avatar do NEXUS']"
        avatar_select = (By.XPATH, avatar + "//select")
        Select(wait.until(conditions.element_to_be_clickable(avatar_select))).select_by_value("ana")
        click((By.XPATH, avatar + "//button[.='Aplicar aparência']"))
        browser.refresh()
        navigate("Configurações")
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "ana")
        click((
            By.XPATH, avatar + "//button[.='Restaurar avatar padrão']",
        ))
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "spectral")
        print("Native Tauri avatar persistence and reset passed")

        navigate("Tarefas")
        agent_settings = "//section[h2='Configurações — Agentes e áreas']"
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, agent_settings + "//article[h3='Planejamento']//input[@type='checkbox']",
        )))
        print("Native Tauri agent availability loaded")

        local = build_opener(ProxyHandler({}))
        headers = {**authorization, "Content-Type": "application/json"}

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

        navigate("Conhecimento")
        click((By.XPATH, "//button[.='Buscar memórias']"))
        click((
            By.CSS_SELECTOR, ".memory-node[aria-label='Nota de teste A']",
        ))
        memory_detail = (By.CSS_SELECTOR, ".memory-graph-content")
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste A"))
        wait.until(conditions.text_to_be_present_in_element((
            By.CSS_SELECTOR, ".memory-graph-detail",
        ), "Tema compartilhado: teste"))
        click((
            By.XPATH, "//aside[@aria-label='Detalhes da memória']//button[.='Nota de teste B']",
        ))
        wait.until(conditions.text_to_be_present_in_element(memory_detail, "Nota de teste B"))
        print("Native Tauri memory graph navigation passed")

        click((
            By.XPATH, "//summary[.='Prévia de voz']",
        ))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[@aria-label='Chat local']//h2[.='Prévia de voz local']",
        )))
        speak = browser.find_element(By.XPATH, "//button[.='Ouvir prévia']")
        assert not speak.is_enabled(), "Voice playback should require a voice and text"
        click((
            By.CSS_SELECTOR, ".chat-input-wrap button[aria-label='Microfone']",
        ))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH,
            "//button[.='Ativar microfone'] | //p[contains(., 'Ditado local indisponível')]",
        )))
        print("Native Tauri microphone button and local dictation panel available")

        navigate("Câmera e arquivos")
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//h2[.='Anexar arquivo']",
        )))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//p[.='Câmera desligada' or contains(., 'Captura de câmera indisponível')]",
        )))
        print("Native Tauri camera page loaded without starting capture")

        browser.execute_script("""
            const contents = new DataTransfer();
            contents.items.add(new File(["sample"], "smoke.txt", {type: "text/plain"}));
            document.querySelector(".chat-input-wrap").dispatchEvent(
                new DragEvent("drop", {bubbles: true, cancelable: true, dataTransfer: contents})
            );
        """)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//p[contains(., 'Arquivo anexado: smoke.txt')]",
        )))
        click((By.XPATH, "//button[.='Remover arquivo']"))
        wait.until(conditions.invisibility_of_element_located((
            By.XPATH, "//p[contains(., 'Arquivo anexado: smoke.txt')]",
        )))
        print("Native Tauri chat accepted and removed a simulated file drop")

        navigate("Workspace")
        notes = "//section[h2='Notas do workspace']"
        title = wait.until(conditions.element_to_be_clickable((
            By.XPATH, notes + "//label[starts-with(., 'Título')]/input",
        )))
        browser.execute_script("arguments[0].scrollIntoView({block: 'center'});", title)
        title.send_keys("Verificação do workspace")
        markdown = browser.find_element(By.XPATH, notes + "//textarea")
        markdown.send_keys("Nota exportada pelo smoke")
        click((By.XPATH, notes + "//button[.='Salvar nota']"))
        click((By.XPATH, notes + "//button[normalize-space()='Exportar nota salva para o vault']"))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, notes + "//p[@role='status']",
        ), "Nota exportada em"))
        exports = list((Path(data) / "nexus/foundation/Vault/NEXUS-managed").glob("workspace-*.md"))
        assert len(exports) == 1
        assert exports[0].read_text() == "# Verificação do workspace\n\nNota exportada pelo smoke"
        print("Native Tauri Workspace note saved and exported to the isolated vault")

        exports[0].write_text("# Verificação do workspace\n\nEditada no vault", encoding="utf-8")
        click((By.XPATH, notes + "//button[.='Revisar alterações do vault']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, notes + "//pre[.='Editada no vault']",
        )))
        assert markdown.get_property("value") == "Nota exportada pelo smoke"
        click((By.XPATH, notes + "//button[.='Carregar versão do vault no editor']"))
        wait.until(lambda _: markdown.get_property("value") == "Editada no vault")
        click((By.XPATH, notes + "//button[.='Salvar nota']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, notes + "//summary[.='Versões anteriores']",
        )))
        print("Native Tauri Workspace vault edit reviewed and saved as a new local revision")

        navigate("Tarefas")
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
        navigate("Tarefas")
        remove_event = (By.XPATH, agenda + "//button[@aria-label='Remover evento Evento do smoke']")
        wait.until(conditions.element_to_be_clickable(remove_event)).click()
        wait.until(conditions.invisibility_of_element_located(remove_event))

        navigate("Monitor")
        check_section = "//section[h2='Integridade do banco local']"
        wait.until(conditions.element_to_be_clickable((
            By.XPATH, check_section + "//button[.='Verificar SQLite']",
        ))).click()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, check_section + "//*[@role='status']",
        ), "verificação rápida do SQLite passou"))

        navigate("Guardian")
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
        print("Native Tauri agenda, SQLite and Guardian audit passed")


if __name__ == "__main__":
    main()
