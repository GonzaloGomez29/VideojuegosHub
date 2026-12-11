from uuid import uuid4

import pytest
import requests
from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from tests.selenium_support import close_driver, get_host_for_selenium_testing, initialize_driver

pytestmark = pytest.mark.e2e


def test_manage_sessions_and_log_out_from_the_profile():
    driver = initialize_driver()
    try:
        host = get_host_for_selenium_testing()
        wait = WebDriverWait(driver, 15)
        email = f"sessions-{uuid4().hex}@example.com"
        password = uuid4().hex
        driver.get(f"{host}/signup/")
        for field, value in {"name": "Session", "surname": "Test", "email": email, "password": password}.items():
            driver.find_element(By.NAME, field).send_keys(value)
        driver.find_element(By.ID, "submit").click()
        wait.until(EC.url_to_be(f"{host}/"))

        with requests.Session() as other:
            other.headers["User-Agent"] = "Mozilla/5.0 (Android 15) Chrome/132.0 Mobile Safari/537.36"
            form = other.get(f"{host}/login", timeout=10)
            token = BeautifulSoup(form.text, "html.parser").find("input", {"name": "csrf_token"})["value"]
            login = other.post(
                f"{host}/login",
                data={"email": email, "password": password, "remember_me": "y", "csrf_token": token},
                allow_redirects=False,
                timeout=10,
            )
            assert login.status_code == 302 and other.cookies.get("remember_token")
            profile = f"{host}/profile/summary"
            assert other.get(profile, allow_redirects=False, timeout=10).status_code == 200
            original_cookies = {name: other.cookies[name] for name in ("session", "remember_token")}

            driver.get(profile)
            driver.find_element(By.LINK_TEXT, "Active sessions").click()
            button = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, 'button[aria-label*="Android"]')))
            button.click()
            wait.until(EC.text_to_be_present_in_element((By.TAG_NAME, "body"), "Session closed."))
            assert "Current session" in driver.find_element(By.TAG_NAME, "body").text

            for name, value in original_cookies.items():
                with requests.Session() as replay:
                    replay.headers["User-Agent"] = other.headers["User-Agent"]
                    denied = replay.get(profile, cookies={name: value}, allow_redirects=False, timeout=10)
                    assert denied.status_code == 302 and "/login" in denied.headers["Location"], name

        driver.find_element(By.CSS_SELECTOR, 'a.sidebar-link[href="/logout"]').click()
        wait.until(EC.url_to_be(f"{host}/logout"))
        assert driver.find_element(By.CSS_SELECTOR, 'a.sidebar-link[href="/logout"]').is_displayed()
        driver.find_element(By.CSS_SELECTOR, 'form[action="/logout"] button[type="submit"]').click()
        wait.until(EC.url_to_be(f"{host}/"))
        driver.get(profile)
        wait.until(EC.url_contains("/login"))
    finally:
        close_driver(driver)
