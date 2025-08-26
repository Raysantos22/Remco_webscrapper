# Cleaned version of the refactored script (without unused `parsel` import)
import csv
import logging
import ssl
import time
import os
from datetime import date

import certifi
import pandas as pd
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from undetected_chromedriver import Chrome, ChromeOptions

# ------------------- CONFIG -------------------

POSTCODES = [
    "2000", "2112", "2444", "3000", "3163", "3350", "4000",
    "4101", "4700", "5000", "5031", "5290", "6000", "6151",
    "6725", "7000", "7310", "0870"
]

# Update this to match your actual file name
CSV_INPUT = './best_seller_Baby_20250826.csv'  # Example - replace with your actual file name
CSV_OUTPUT = 'affected_by_postage.csv'
SCRAPED_CSV = './get_postage_gpt_test.csv'

# Check if the scraped CSV file exists, if not create empty list
try:
    scraped_df = pd.read_csv(SCRAPED_CSV)
    scraped_sku = scraped_df['SKU'].to_list()
    print(f"Found {len(scraped_sku)} already scraped SKUs")
except FileNotFoundError:
    scraped_sku = []
    print("No existing scraped file found. Starting fresh.")
    # Create the CSV file with headers if it doesn't exist
    with open(SCRAPED_CSV, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        # Write header row with SKU and all postcodes
        header = ['SKU'] + POSTCODES
        writer.writerow(header)

HEADLESS_MODE = True
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/92.0.4515.159 Safari/537.36"
)

ssl_context = ssl.create_default_context(cafile=certifi.where())
today_str = date.today().strftime('%Y%m%d')

# ------------------- DRIVER SETUP -------------------

def setup_driver(headless=False) -> Chrome:
    options = ChromeOptions()
    options.add_argument(f"--user-agent={USER_AGENT}")
    if headless:
        options.add_argument("--headless")
        options.add_argument("--disable-gpu")

    service = Service()
    driver = Chrome(service=service, options=options)
    driver.implicitly_wait(10)
    return driver

# ------------------- POSTCODE CHECK -------------------

def class_does_not_contain(locator, class_name):
    def _predicate(driver):
        element = driver.find_element(*locator)
        return class_name not in element.get_attribute("class")
    return _predicate

def check_postcode(postcode: str, driver: Chrome, sku_results: dict, sku: str) -> bool:
    wait = WebDriverWait(driver, 10)

    try:
        time.sleep(0.75)
        wait.until(EC.element_to_be_clickable((By.ID, "nav-global-location-slot")))
        location_div = driver.find_element(By.ID, "nav-global-location-slot")

        try:
            location_div.click()
        except:
            close_button = driver.find_element(By.XPATH, '//button[@data-action="a-popover-close"]')
            close_button.click()
            location_div.click()

        time.sleep(0.75)
        wait.until(EC.element_to_be_clickable(
            (By.XPATH, '//input[@data-action="GLUXPostalCodeWithCityInputAction"]')))
        postcode_input = driver.find_element(
            By.XPATH, '//input[@data-action="GLUXPostalCodeWithCityInputAction"]')
        postcode_input.send_keys(postcode)

        time.sleep(0.75)
        locator = (By.ID, "GLUXPostalCodeWithCity_DropdownButton")
        wait.until(class_does_not_contain(locator, "a-button-disabled"))
        driver.find_element(*locator).click()

        time.sleep(0.75)
        location_option = wait.until(EC.presence_of_element_located((By.CLASS_NAME, "a-dropdown-item")))
        location_option.click()

        time.sleep(0.75)
        apply_button = wait.until(EC.element_to_be_clickable((By.ID, "GLUXPostalCodeWithCityApplyButton")))
        apply_button.click()

        time.sleep(0.75)
        # is_available = "currently unavailable" not in driver.page_source.lower()
        try:
            add_to_cart_button = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='add-to-cart-button']"))
            )
        except Exception:
            add_to_cart_button = None
        if add_to_cart_button is not None:
            is_available = True
        else:
            is_available = False
        sku_results.setdefault(sku, {})[postcode] = is_available
        
        return True

    except Exception as e:
        logging.error("Failed checking postcode %s for SKU %s: %s", postcode, sku, e)
        return False

# ------------------- SCRAPER -------------------

def scrape_sku(driver: Chrome, sku: str, postcodes: list[str]) -> dict:
    results = {}
    try:
        driver.get(f"https://www.amazon.com.au/dp/{sku}?")
        for postcode in postcodes:
            if not check_postcode(postcode, driver, results, sku):
                break
            time.sleep(0.75)
        print(f"successfully scraped: {sku}")
    except Exception as e:
        logging.error("Scraping error for SKU %s: %s", sku, e)
    return results

# ------------------- CSV WRITER -------------------

def save_results_to_csv(results: dict, filename: str):
    all_postcodes = sorted({pc for sku_data in results.values() for pc in sku_data})
    with open(filename, mode="a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for sku, pc_data in results.items():
            row = [sku] + [pc_data.get(pc, "") for pc in all_postcodes]
            writer.writerow(row)

# ------------------- MAIN -------------------

def main():
    # Option: Read from multiple category files
    import glob
    csv_files = glob.glob('./best_seller_*.csv')
    
    if not csv_files:
        print("Error: No best_seller CSV files found!")
        return
    
    print(f"Found {len(csv_files)} CSV files: {csv_files}")
    
    # Combine all CSV files into one DataFrame
    all_dataframes = []
    for file in csv_files:
        try:
            # Read CSV without header since the files don't have proper headers
            df_temp = pd.read_csv(file, header=None)
            print(f"\nAnalyzing {file}:")
            print(f"Shape: {df_temp.shape}")
            
            # The CSV has no headers, so column 0 contains all the SKUs
            # Flatten all columns into a single series of SKUs
            all_skus = []
            for col in df_temp.columns:
                # Add all non-null values from this column
                skus_in_col = df_temp[col].dropna().astype(str).str.strip()
                # Filter out empty strings
                skus_in_col = skus_in_col[skus_in_col != '']
                all_skus.extend(skus_in_col.tolist())
            
            if all_skus:
                # Create a proper DataFrame with SKU column
                df_clean = pd.DataFrame({'sku': all_skus})
                # Remove duplicates
                df_clean = df_clean.drop_duplicates()
                all_dataframes.append(df_clean)
                print(f"✓ Loaded {len(df_clean)} unique SKUs from {file}")
            else:
                print(f"✗ No valid SKU data found in {file}")
                
        except Exception as e:
            print(f"Error reading {file}: {e}")
    
    if not all_dataframes:
        print("Error: No valid data found in CSV files!")
        return
    
    df = pd.concat(all_dataframes, ignore_index=True)
    # Remove duplicates
    df = df.drop_duplicates(subset=['sku'])
    print(f"Total unique SKUs: {len(df)}")
    driver = setup_driver(HEADLESS_MODE)
    url_list = df['sku'].iloc[6429:8000].tolist()
    # url_list = ["B0BKL5BCK7"]
    
    print(f"Processing {len(url_list)} SKUs...")
    processed_count = 0
    
    for sku in url_list:
        if sku in scraped_sku:
            print(f"Skipping already scraped SKU: {sku}")
            continue
        result = scrape_sku(driver, sku, POSTCODES)
        save_results_to_csv(result, SCRAPED_CSV)
        processed_count += 1
        
        if processed_count % 10 == 0:
            print(f"Processed {processed_count} new SKUs...")
    
    print(f"Completed! Processed {processed_count} new SKUs.")
    driver.quit()

if __name__ == "__main__":
    main()