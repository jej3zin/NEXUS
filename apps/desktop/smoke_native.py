"""Exercise the packaged Foundation desktop through its native WebDriver."""

import argparse
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
import shutil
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
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.file_detector import UselessFileDetector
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


@contextmanager
def foundation(backend, environment, port):
    command = [sys.executable, "-m", "uvicorn", "nexus.main:app", "--host", "127.0.0.1", "--port", str(port)]
    with service(command, backend, environment) as api:
        token_file = Path(environment["XDG_DATA_HOME"]) / "nexus/foundation/api-token"
        deadline = time.monotonic() + 20
        while not token_file.exists():
            if api.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("Foundation backend failed to initialize")
            time.sleep(0.1)
        root = f"http://127.0.0.1:{port}"
        authorization = {"Authorization": "Bearer " + token_file.read_text().strip()}
        wait_for_service(root + "/health", api, headers=authorization)
        yield root, authorization


def verify_backup_restore(backend, environment, data):
    snapshots = list((Path(data) / "nexus/foundation/backups").glob("*.db"))
    if len(snapshots) != 1:
        raise RuntimeError("Expected the one backup created through the native UI")
    with TemporaryDirectory() as recovered_data:
        restored = Path(recovered_data) / "nexus/foundation/nexus.db"
        restored.parent.mkdir(parents=True, mode=0o700)
        shutil.copyfile(snapshots[0], restored)
        restored.chmod(0o600)
        with socket.socket() as listen:
            listen.bind(("127.0.0.1", 0))
            port = listen.getsockname()[1]
        with foundation(backend, dict(environment, XDG_DATA_HOME=recovered_data), port) as (root, authorization):
            opener = build_opener(ProxyHandler({}))
            request = Request(root + "/api/v1/memories/export", headers=authorization)
            with opener.open(request, timeout=5) as response:
                stored = {row["content"] for row in json.load(response)}
            expected = {"Nota de teste A", "Nota de teste B", "Nota isolada"}
            if stored != expected:
                raise RuntimeError("Restored memory contents differed from the saved fixture")
    print("Native Tauri backup restored and reopened through a separate Foundation backend")


def verify_live_ollama(browser, click, composer, navigate, opener, headers, model, comparison):
    with opener.open("http://127.0.0.1:11434/api/version", timeout=5) as response:
        provider_version = json.load(response)["version"]
    api = "http://127.0.0.1:8765/api/v1/"

    def request(path, payload=None, timeout=10):
        raw = json.dumps(payload).encode() if payload is not None else None
        with opener.open(Request(api + path, data=raw, headers=headers), timeout=timeout) as response:
            return json.load(response)

    installed = {entry["name"]: entry["digest"] for entry in request("model-router/catalog")["installed"]}
    if model not in installed or comparison is not None and comparison not in installed:
        raise RuntimeError("Install the explicitly selected Ollama models before validating offline")

    navigate("Início")
    model_selector = (By.CSS_SELECTOR, "select[aria-label='Modelo do chat']")
    wait = WebDriverWait(browser, 90)
    select = Select(wait.until(conditions.element_to_be_clickable(model_selector)))
    wait.until(lambda _driver: any(option.get_attribute("value") == model for option in select.options))
    select.select_by_value(model)
    click(composer)
    field = browser.find_element(*composer)
    field.send_keys(Keys.CONTROL, "a")
    field.send_keys("Reply with a single word confirming that the local connection works.")
    started = time.monotonic()
    click((By.CSS_SELECTOR, "button[aria-label='Enviar mensagem']"))
    def completed(driver):
        errors = driver.find_elements(By.CSS_SELECTOR, ".chat-dock[data-generating='false'] .chat-error")
        if errors:
            raise RuntimeError("Native Ollama generation failed: " + errors[0].text)
        return conditions.visibility_of_element_located((
            By.CSS_SELECTOR, ".chat-turn .chat-message.assistant > p",
        ))(driver)

    reply = wait.until(completed)
    if not reply.text.strip():
        raise RuntimeError("Ollama produced an empty chat response")
    print(json.dumps({
        "evidence": "native_ollama_chat", "provider_version": provider_version, "model": model,
        "digest": installed[model], "elapsed_ms": round((time.monotonic() - started) * 1000),
    }, sort_keys=True), flush=True)

    if comparison is not None:
        for agent in ("planner", "archivist", "reviewer"):
            started = time.monotonic()
            report = request(f"agents/evaluations/{agent}", {
                "baseline": model, "candidate": comparison, "suite": "specialist-exact-v3", "confirmed": True,
            }, timeout=135)
            if report["id"] not in {item["id"] for item in request(f"agents/evidence/{agent}")["comparisons"]}:
                raise RuntimeError("Local evaluation was not persisted")
            fields = ("id", "agent", "suite", "baseline", "candidate", "total",
                      "baseline_passed", "candidate_passed", "gains", "losses", "options", "methodology", "budget_exhausted")
            print(json.dumps({"evidence": "local_model_comparison", "provider_version": provider_version,
                              "elapsed_ms": round((time.monotonic() - started) * 1000),
                              **{name: report[name] for name in fields}}, sort_keys=True), flush=True)
        review = request("evolution/review")
        selected = next((item for item in review["comparisons"]
                         if item["baseline"]["digest"] == installed[model]
                         and item["candidate"]["digest"] == installed[comparison]), None)
        if selected is None or set(selected["specialists"]) != {"planner", "archivist", "reviewer"}:
            raise RuntimeError("The release review did not resolve the three stored comparisons")
        print(json.dumps({"evidence": "evolution_review", "suite": review["criteria"],
                          "comparison_status": selected["comparison_status"],
                          "promotion_status": review["promotion_status"]}, sort_keys=True), flush=True)
        navigate("Núcleo Evolutivo")
        click((By.XPATH, "//button[normalize-space()='Validação']"))
        click((By.XPATH, "//button[normalize-space()='Consultar evidências locais']"))
        comparison_row = (By.XPATH, "//details/summary[contains(., ' → ')]")
        wait.until(conditions.text_to_be_present_in_element(comparison_row, f"{model} → {comparison}"))
        click(comparison_row)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, f"//details[@open]//code[.='{installed[comparison]}']",
        )))
        print("Native Tauri rendered persisted model comparison and exact model digest")



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("application", type=Path)
    parser.add_argument("--ollama-model", help="Also exercise native chat with this installed local model")
    parser.add_argument("--compare-model", help="Also compare the two installed models across the three specialist suites")
    args = parser.parse_args()
    if args.compare_model and (not args.ollama_model or args.compare_model == args.ollama_model):
        parser.error("--compare-model requires a distinct --ollama-model")
    desktop = Path(__file__).resolve().parent
    backend = desktop.parent / "backend"
    application = args.application.resolve(strict=True)
    with socket.socket() as proxy_socket, socket.socket() as native_socket:
        proxy_socket.bind(("127.0.0.1", 0))
        native_socket.bind(("127.0.0.1", 0))
        driver_port = proxy_socket.getsockname()[1]
        native_port = native_socket.getsockname()[1]
    driver_url = f"http://127.0.0.1:{driver_port}"

    with TemporaryDirectory() as data, ExitStack() as stack:
        environment = dict(os.environ, XDG_DATA_HOME=data, GDK_BACKEND="x11")
        _, authorization = stack.enter_context(foundation(backend, environment, 8765))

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
            click((By.CSS_SELECTOR, ".header-navigation > summary"))
            click((
                By.XPATH, f"//nav[@aria-label='Todas as telas e ações']/button[normalize-space()='{label}']",
            ))
            wait.until(conditions.invisibility_of_element_located((
                By.CSS_SELECTOR, ".header-navigation-panel",
            )))

        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
        composer = (By.CSS_SELECTOR, "textarea[aria-label='Mensagem para o NEXUS']")
        wait.until(conditions.element_to_be_clickable(composer)).send_keys("Rascunho do smoke")
        navigate("Configurações")
        wait.until(conditions.visibility_of_element_located((By.XPATH, "//h1[.='Atlas de Controle']")))
        navigate("Início")
        wait.until(conditions.visibility_of_element_located((By.CSS_SELECTOR, ".spectral-orb")))
        draft = browser.find_element(*composer)
        assert draft.get_attribute("value") == "Rascunho do smoke"
        # WebKit clear() can fail after navigation even when the draft is visible.
        # Focus through the native click helper, then use actual keyboard input.
        click(composer)
        browser.find_element(*composer).send_keys(Keys.CONTROL, "a", Keys.NULL, Keys.BACKSPACE)
        wait.until(lambda driver: driver.find_element(*composer).get_attribute("value") == "")
        navigate("Configurações")

        health = (By.XPATH, "//section[h2='Backend local']//*[@role='status']")
        health_button = (By.XPATH, "//button[normalize-space()='Verificar conexão']")
        click(health_button)
        wait.until(conditions.text_to_be_present_in_element(health, "Operacional"))

        navigate("Portal Espectral")
        plugins_button = (By.XPATH, "//button[normalize-space()='Atualizar plugins']")
        click(plugins_button)
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//section[h2='Integrações']//p[contains(., 'memory-search') and contains(., 'Desativado')]",
        )))
        navigate("Pulso Vital")
        diagnostics_button = (By.XPATH, "//button[normalize-space()='Consultar diagnóstico Linux']")
        click(diagnostics_button)
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//section[h2='Diagnóstico Linux']//dt[.='Banco SQLite']/following-sibling::dd[1]",
        ), "Presente"))
        print("Native Tauri health, plugin listing and Linux diagnostics passed")

        navigate("Forja Evolutiva")
        isolation_button = (By.XPATH, "//button[normalize-space()='Testar Bubblewrap local']")
        click(isolation_button)
        isolation_status = (By.XPATH, "//dt[.='Ambiente experimental']/following-sibling::dd[@role='status']")
        wait.until(lambda driver: "pendente" not in driver.find_element(*isolation_status).text.lower())
        print("Native Tauri rendered the fixed Bubblewrap diagnostic")

        navigate("Núcleo Evolutivo")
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

        navigate("Órbita Operacional")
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

        navigate("Estúdio de Identidade")
        avatar = "//section[.//h2='Avatar do NEXUS']"
        avatar_select = (By.XPATH, avatar + "//select")
        Select(wait.until(conditions.element_to_be_clickable(avatar_select))).select_by_value("ana")
        click((By.XPATH, avatar + "//button[.='Aplicar prévia']"))
        browser.refresh()
        navigate("Estúdio de Identidade")
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "ana")
        click((
            By.XPATH, avatar + "//button[.='Restaurar avatar padrão']",
        ))
        wait.until(lambda driver: driver.find_element(*avatar_select).get_attribute("value") == "spectral")
        print("Native Tauri avatar persistence and reset passed")

        navigate("Órbita Operacional")
        agent_settings = "//section[header/h2='Constelação de Inteligências']"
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
            By.CSS_SELECTOR, ".memory-node[aria-label^='Nota de teste A · ']",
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
        attachment_row = "//div[@aria-label='Anexos selecionados']/p[contains(., 'smoke.txt')]"
        wait.until(conditions.visibility_of_element_located((By.XPATH, attachment_row)))
        click((By.XPATH, attachment_row + "/button[normalize-space()='Remover']"))
        wait.until(conditions.invisibility_of_element_located((By.XPATH, attachment_row)))
        print("Native Tauri chat accepted and removed a simulated file drop")

        from hashlib import sha256
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        artifact = b"NEXUS native seal fixture"
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes_raw()
        manifest = json.dumps({
            "schema": "nexus.seal.v1",
            "instance_id": "12345678-1234-1234-1234-123456789abc",
            "generation": "NX-001",
            "version": "1.0.0",
            "created_at": "2026-11-30T00:00:00Z",
            "sha256": sha256(artifact).hexdigest(),
            "key_sha256": sha256(public).hexdigest(),
        }, sort_keys=True, separators=(",", ":")).encode("ascii")
        navigate("Impressão Espectral")
        for name, contents in (
            ("manifest", manifest), ("artifact", artifact), ("key", public),
            ("signature", key.sign(b"NEXUS/Selo-de-Origem/v1\x00" + manifest)),
        ):
            fixture = Path(data) / (name + ".bin")
            fixture.write_bytes(contents)
            field = (By.CSS_SELECTOR, f"input[type=file][name='{name}']")
            with browser.file_detector_context(UselessFileDetector):
                wait.until(conditions.presence_of_element_located(field)).send_keys(str(fixture))
        click((By.XPATH, "//button[normalize-space()='Verificar integridade']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//*[@role='status']/strong[normalize-space()='Integridade confirmada']",
        )))
        print("Native Tauri verified a locally signed artifact")

        click((By.XPATH, "//button[normalize-space()='Criar identidade']"))
        password = "phrase for native test only"
        identity_password = (By.CSS_SELECTOR, "input[type=password][name='passphrase']")
        wait.until(conditions.element_to_be_clickable(identity_password)).send_keys(password)
        submit_identity = (By.XPATH, "//button[normalize-space()='Revisar e confirmar']")
        click(submit_identity)
        wait.until(conditions.alert_is_present()).accept()
        click((By.XPATH, "//button[normalize-space()='Assinar arquivo local']"))
        input_file = (
            By.XPATH, "//section[h2='Identidade e assinatura local']//input[@name='artifact']",
        )
        with browser.file_detector_context(UselessFileDetector):
            wait.until(conditions.presence_of_element_located(input_file)).send_keys(str(Path(data) / "artifact.bin"))
        wait.until(conditions.element_to_be_clickable(identity_password)).send_keys(password)
        click(submit_identity)
        wait.until(conditions.alert_is_present()).accept()
        wait.until(conditions.visibility_of_element_located((By.LINK_TEXT, "Baixar assinatura")))
        print("Native Tauri created an encrypted identity and signed a local artifact")

        navigate("Configurações")
        click((By.XPATH, "//button[normalize-space()='Armazenamento']"))
        click((By.XPATH, "//button[normalize-space()='Criar cópia verificada']"))
        wait.until(conditions.alert_is_present()).accept()
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//*[@role='status' and contains(., 'Cópia verificada criada')]",
        )))
        print("Native Tauri produced a verified private backup")
        verify_backup_restore(backend, environment, data)

        click((By.XPATH, "//button[normalize-space()='Manutenção']"))
        click((By.XPATH, "//button[normalize-space()='Gravar âncora']"))
        click((By.XPATH, "//button[normalize-space()='Revisar âncora gravada']"))
        click((By.XPATH, "//button[normalize-space()='Aplicar preferências']"))
        wait.until(conditions.alert_is_present()).accept()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//section[h2='Âncora de Configuração']//*[@role='status']",
        ), "Preferências da âncora aplicadas."))
        navigate("Ecos do Tempo")
        wait.until(conditions.visibility_of_element_located((
            By.CSS_SELECTOR, ".workspace-view:not([hidden]) input[type=search]",
        )))
        memory_event = "(//div[contains(@class,'workspace-view') and not(@hidden)]//details[contains(@class,'timeline-record')][summary[contains(.,'Memórias')]])[1]"
        click((By.XPATH, memory_event + "/summary"))
        click((By.XPATH, memory_event + "//button[normalize-space()='Abrir painel relacionado']"))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//h1[normalize-space()='Conhecimento']",
        )))
        wait.until(conditions.visibility_of_element_located((
            By.XPATH, "//article[h3='Memória selecionada']/pre[contains(.,'Nota')]",
        )))
        print("Native Tauri restored a preference anchor and resolved a memory from the activity timeline")

        navigate("Guardian")
        click((By.XPATH, "//button[normalize-space()='Acionar Protocolo Eclipse']"))
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//h2[.='Escudo Espectral']/following-sibling::p[@role='status'][1]",
        ), "Protocolo Eclipse ativo"))
        click((By.XPATH, "//button[normalize-space()='Diagnosticar recuperação']"))
        click((By.XPATH, "//button[normalize-space()='Retomar']"))
        wait.until(conditions.alert_is_present()).accept()
        wait.until(conditions.text_to_be_present_in_element((
            By.XPATH, "//h2[.='Escudo Espectral']/following-sibling::p[@role='status'][1]",
        ), "Guardian ativo"))
        print("Native Tauri exercised Eclipse containment and recovery")
        if args.ollama_model:
            verify_live_ollama(browser, click, composer, navigate, local, headers, args.ollama_model, args.compare_model)


if __name__ == "__main__":
    main()
