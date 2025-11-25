# tests/system/rest/conftest.py
pytest_plugins = ["tests.system.conftest"]
# Fixtures specific to REST API system tests

import subprocess
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from testcontainers.core.container import DockerContainer
from testcontainers.core.waiting_utils import wait_for_logs

# Define paths - relative to this conftest.py or project root
# PROJECT_ROOT is now accessible from the shared conftest,
# but if direct access is needed for other things:
# CURRENT_DIR_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
# For sys.path, it's better to handle this via pyproject.toml and editable installs.
# However, if still needed for some reason:
# if str(CURRENT_DIR_PROJECT_ROOT) not in sys.path:
#    sys.path.insert(0, str(CURRENT_DIR_PROJECT_ROOT))


# Hook to capture test failure information
@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()

    if rep.when == "call" and rep.failed:
        if "rest_api_service" in item.fixturenames:
            api_container = getattr(item.session, "api_container_instance", None)
            if api_container:
                print(f"\n--- Test Failed: Capturing REST API container logs for {item.name} ---")
                try:
                    stdout, stderr = api_container.get_logs()
                    if stdout:
                        print("--- STDOUT ---")
                        print(stdout.decode(errors="replace"))
                    if stderr:
                        print("--- STDERR ---")
                        print(stderr.decode(errors="replace"))
                except Exception as e:
                    print(f"Error capturing container logs: {e}")
                print("--- End of logs ---")
            else:
                print(
                    f"\n--- Test Failed: {item.name}, but api_container_instance not found "
                    f"on session. Logs not captured. ---"
                )


@pytest.fixture(scope="session", autouse=True)
def ensure_container_warmup(rest_api_service):
    """Auto-use fixture to ensure container is started during session setup, not first test."""
    # This fixture depends on rest_api_service, which forces container startup during session setup
    # The autouse=True means this runs automatically before any tests, distributing startup cost
    pass


@pytest.fixture(scope="session")
def rest_api_service(postgres_db: str, system_test_network, request):
    """Session-scoped REST API container on the shared network."""
    project_root_for_make = Path(__file__).resolve().parent.parent.parent  # For make command

    try:
        subprocess.run(["docker", "inspect", "arqe-rest-prod:latest"], check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError:
        print("'arqe-rest-prod:latest' image not found. Attempting to build via make...")
        try:
            make_process = subprocess.run(
                ["make", "build-rest-image"], cwd=project_root_for_make, check=True, capture_output=True, text=True
            )
            print(f"'arqe-rest-prod:latest' built. STDOUT: {make_process.stdout}")
        except subprocess.CalledProcessError as e:
            pytest.fail(f"Failed to build 'arqe-rest-prod:latest': \nSTDOUT: {e.stdout}\nSTDERR: {e.stderr}")

    with (
        DockerContainer("arqe-rest-prod:latest")
        .with_env("DATABASE_URL", postgres_db)  # postgres_db is from shared conftest
        .with_env("MOCK_CLERK_AUTH", "true")
        .with_env("CLERK_SECRET_KEY", "dummy_test_key_for_mock_mode")
        .with_env("PORT", "8080")
        .with_exposed_ports("8080")
        .with_network(system_test_network)  # system_test_network is from shared conftest
    ) as api_container:
        request.session.api_container_instance = api_container
        wait_for_logs(api_container, r"Uvicorn running on http://0.0.0.0:8080", timeout=60)
        host = api_container.get_container_host_ip()
        port = api_container.get_exposed_port("8080")
        base_url = f"http://{host}:{port}"
        print(f"REST API service running at {base_url}")
        yield base_url


@pytest_asyncio.fixture
async def async_http_client():
    async with httpx.AsyncClient() as client:
        yield client
