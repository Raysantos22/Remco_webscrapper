import json
import time
import csv
import random
import logging
import traceback
from datetime import datetime, timedelta, date
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests
from parsel import Selector
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("scraper.log"),
        logging.StreamHandler()
    ]
)

today = date.today().strftime('%Y%m%d')
OUTPUT_FILE = f'tracking_details_{today}_2.csv'

def write_csv_header():
    pass
    with open(OUTPUT_FILE, 'w', newline='', encoding='utf8', errors='ignore') as f:
        writer = csv.writer(f)
        writer.writerow(['profile name', 'title', 'order_id', 'delivery status', 'tracking id', 'status detail', 'delivery by', 'last update', 'delivered date', 'location'])

def is_recent_dates(date_string):
    current_date = datetime.now()
    threshold_date = current_date - timedelta(days=21)
    try:
        if isinstance(date_string, (datetime, date)):
            date_string = date_string.strftime("%d %B")
        cleaned = date_string.replace("Delivered ", "")
        date_object = datetime.strptime(cleaned, "%d %B").replace(year=current_date.year)
        if date_object > current_date:
            date_object = date_object.replace(year=current_date.year - 1)
        return threshold_date <= date_object
    except Exception as e:
        logging.warning(f"Date parsing error: {e}")
        return True

def run_profile(profile_id):
    try:
        url = f'http://127.0.0.1:20001/api/v1/profile/start?automation=true&profileId={profile_id}'
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        session_info = resp.json()
    except Exception as e:
        logging.error(f"Failed to start profile {profile_id}: {e}")
        return None

    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    try:
        driver = webdriver.Remote(command_executor=session_info['value'], options=options)
        driver.set_page_load_timeout(20)
        driver.implicitly_wait(10)
        return driver
    except Exception as e:
        logging.error(f"WebDriver connection failed: {e}")
        return None

def get_profile_ids():
    df = pd.read_csv('./profiles.csv')
    return [{row['uuid']: row['name']} for _, row in df.iterrows()]

def write_row(data):
    with open(OUTPUT_FILE, 'a', newline='', encoding='utf8', errors='ignore') as f:
        writer = csv.writer(f)
        writer.writerow(data)

def safe_text(driver, by, locator, timeout=10, attr="textContent", required=False):
    try:
        el = WebDriverWait(driver, timeout).until(EC.presence_of_element_located((by, locator)))
        if attr == "textContent":
            return el.get_attribute("textContent").strip()
        return el.text.strip()
    except Exception as e:
        if required:
            raise
        logging.debug(f"safe_text miss for {by} {locator}: {e}")
        return None


def get_data(url, driver, profile_name, depth=0, max_depth=5):
    wait = WebDriverWait(driver, 10)
    if depth >= max_depth:
        logging.info("Max page depth reached.")
        return

    try:
        driver.get(url)
        main_response = Selector(driver.page_source)
        div_boxes = main_response.css('.a-box-group')

        recent_dates = 0
        for div in div_boxes:
            if recent_dates >= 6:
                break

            tracking_date = div.xpath('.//div[@class="yohtmlc-shipment-status-primaryText"]/h3/span/text()').get()
            if not is_recent_dates(tracking_date):
                recent_dates += 1
                continue

            title = div.xpath(".//div[@class='yohtmlc-product-title']/text()").get()
            order_id = div.xpath(".//div[@class='yohtmlc-order-id']/span[2]/text()").get()
            a_tag = div.xpath(".//a[contains(text(), 'Track package')]/@href").get()


            if a_tag:
                try:
                    driver.get(f"https://www.amazon.com.au{a_tag}")
                    wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))  # page loaded-ish

                    delivery_status = safe_text(driver, By.XPATH, '//h1[@class="pt-status-main-status"]')  # may be None
                    tracking_id = safe_text(driver, By.XPATH, '//div[@class="pt-delivery-card-trackingId"]')

                    if delivery_status == "Ordered":
                        delivery_by = "Not yet shipped"
                    else:
                        delivery_by = safe_text(driver, By.XPATH, "//h3[contains(normalize-space(.), 'Delivery')]")

                    status = safe_text(driver, By.XPATH, "//div[@class='pt-status-secondary-status']")
                    location = safe_text(driver, By.XPATH, '(//span[@class="tracking-event-location"])[1]')

                    delivered_date, delivered_time, last_update = None, None, None

                    # Open updates panel safely
                    try:
                        btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(., 'See all updates')]")))
                        driver.execute_script("arguments[0].click();", btn)
                        wait.until(EC.presence_of_element_located((By.XPATH, '(//span[@class="tracking-event-date"])[1]')))

                        # If the page shows Delivered entries
                        is_delivered = (delivery_status == "Delivered") or (status and "Delivered" in status)
                        if is_delivered:
                            delivered_date = safe_text(driver, By.XPATH, '(//span[@class="tracking-event-date"])[1]')
                            delivered_time = safe_text(driver, By.XPATH, '(//span[@class="tracking-event-time"])[1]')
                            if delivered_time and delivered_date:
                                delivered_date = f"{delivered_time}, {delivered_date}"
                            delivery_status = "Delivered"
                        else:
                            last_update = safe_text(driver, By.XPATH, '(//span[@class="tracking-event-date"])[1]')
                            if tracking_date:  # ensure tracking_date is defined in your outer loop
                                status = status or tracking_date
                    except Exception as e:
                        logging.warning(f"Updates panel parse failed: {e}", exc_info=True)

                    write_row([profile_name, title, order_id, delivery_status, tracking_id, status, delivery_by, last_update, delivered_date, location])

                except Exception as e:
                    logging.exception(f"Row failed for order {order_id}: {e}")
                    # Fallbacks with strong guards
                    _status = (status or "") if isinstance(status, str) else ""
                    _delivered = ("Delivered" in _status) if _status else False
                    delivered_date_fallback = " ".join(_status.split()[-2:]) if _delivered else (tracking_date or "")
                    write_row([profile_name, title, order_id, tracking_date or "", "", _status or tracking_date or "", "", "", delivered_date_fallback, ""])
            else:
                status = tracking_date
                delivered_date = " ".join(status.split()[-2:]) if (isinstance(status, str) and "Delivered" in status) else tracking_date
                write_row([profile_name, title, order_id, status, "", status, "", "", delivered_date, ""])

        next_url = main_response.xpath('//li[@class="a-last"]/a/@href').get()
        if next_url:
            time.sleep(random.uniform(2, 5))
            get_data(f"https://www.amazon.com.au{next_url}", driver, profile_name, depth + 1, max_depth)
    except Exception as e:
        logging.error(f"Error in get_data: {e}")
        traceback.print_exc()
        driver.quit()
        return

def run_drivers(profiles):
    for profile in profiles:
        key = list(profile.keys())[0]
        name = profile[key]
        try:
            driver = run_profile(key)
            if driver:
                get_data("https://www.amazon.com.au/your-orders/orders?ref_=nav_orders_first", driver, name)
                driver.quit()
        except Exception as e:
            logging.error(f"Profile {key} failed: {e}")
            try:
                driver.quit()
            except:
                continue

        with open('scraped.csv', 'a', newline='', encoding='utf8', errors='ignore') as f:
            writer = csv.writer(f)
            writer.writerow([key])

def automation():
    write_csv_header()
    profiles = get_profile_ids()
    num_threads = 4
    chunk_size = len(profiles) // num_threads + 1
    profile_chunks = [profiles[i:i+chunk_size] for i in range(0, len(profiles), chunk_size)]

    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        executor.map(run_drivers, profile_chunks)

if __name__ == "__main__":
    automation()
