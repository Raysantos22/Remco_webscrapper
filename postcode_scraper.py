# postcode_scraper.py - Heroku compatible version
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

# Use our Heroku-compatible driver
from heroku_driver import setup_driver

# ------------------- CONFIG -------------------

POSTCODES = [
    "2000", "2112", "2444", "3000", "3163", "3350", "4000",
    "4101", "4700", "5000", "5031", "5290", "6000", "6151",
    "6725", "7000", "7310", "0870"
]

# For Heroku, we'll use a smaller batch to avoid memory issues
BATCH_SIZE = 10  # Process 10 SKUs at a time on Heroku

# File paths
SCRAPED_CSV = 'get_postage_results.csv'
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/92.0.4515.159 Safari/537.36"
)

ssl_context = ssl.create_default_context(cafile=certifi.where())
today_str = date.today().strftime('%Y%m%d')

# ------------------- POSTCODE CHECK -------------------

def class_does_not_contain(locator, class_name):
    def _predicate(driver):
        try:
            element = driver.find_element(*locator)
            return class_name not in element.get_attribute("class")
        except:
            return False
    return _predicate

def check_postcode(postcode: str, driver, sku_results: dict, sku: str) -> bool:
    wait = WebDriverWait(driver, 15)  # Increased timeout for Heroku

    try:
        time.sleep(1)  # Slightly longer delays for stability
        
        # Wait for location slot
        location_div = wait.until(EC.element_to_be_clickable((By.ID, "nav-global-location-slot")))

        try:
            location_div.click()
        except Exception:
            try:
                close_button = driver.find_element(By.XPATH, '//button[@data-action="a-popover-close"]')
                close_button.click()
                time.sleep(0.5)
                location_div.click()
            except:
                logging.warning(f"Could not close popup for {sku}")
                return False

        time.sleep(1)
        
        # Enter postcode
        postcode_input = wait.until(EC.element_to_be_clickable(
            (By.XPATH, '//input[@data-action="GLUXPostalCodeWithCityInputAction"]')))
        postcode_input.clear()
        postcode_input.send_keys(postcode)

        time.sleep(1)
        
        # Click dropdown
        locator = (By.ID, "GLUXPostalCodeWithCity_DropdownButton")
        wait.until(class_does_not_contain(locator, "a-button-disabled"))
        dropdown_button = driver.find_element(*locator)
        dropdown_button.click()

        time.sleep(1)
        
        # Select location
        location_option = wait.until(EC.element_to_be_clickable((By.CLASS_NAME, "a-dropdown-item")))
        location_option.click()

        time.sleep(1)
        
        # Apply selection
        apply_button = wait.until(EC.element_to_be_clickable((By.ID, "GLUXPostalCodeWithCityApplyButton")))
        apply_button.click()

        time.sleep(2)  # Wait for page to update
        
        # Check availability
        try:
            add_to_cart_button = wait.until(
                EC.element_to_be_clickable((By.XPATH, "//input[@id='add-to-cart-button']"))
            )
            is_available = True
        except Exception:
            is_available = False
            
        sku_results.setdefault(sku, {})[postcode] = is_available
        logging.info(f"Checked {sku} for {postcode}: {'Available' if is_available else 'Not Available'}")
        
        return True

    except Exception as e:
        logging.error(f"Failed checking postcode {postcode} for SKU {sku}: {e}")
        sku_results.setdefault(sku, {})[postcode] = False
        return False

# ------------------- SCRAPER -------------------

def scrape_sku(driver, sku: str, postcodes: list[str]) -> dict:
    results = {}
    try:
        url = f"https://www.amazon.com.au/dp/{sku}"
        logging.info(f"Scraping {sku}...")
        
        driver.get(url)
        
        # Check if product page loaded properly
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "productTitle"))
            )
        except:
            logging.warning(f"Product page may not have loaded properly for {sku}")
        
        for i, postcode in enumerate(postcodes):
            logging.info(f"Checking postcode {postcode} ({i+1}/{len(postcodes)})")
            
            if not check_postcode(postcode, driver, results, sku):
                logging.warning(f"Failed to check postcode {postcode} for {sku}")
                continue
                
            time.sleep(1)  # Delay between postcode checks
            
        logging.info(f"Successfully scraped: {sku}")
        
    except Exception as e:
        logging.error(f"Scraping error for SKU {sku}: {e}")
        
    return results

# ------------------- CSV WRITER -------------------

def save_results_to_csv(results: dict, filename: str):
    """Save results to CSV with proper headers"""
    if not results:
        return
        
    try:
        # Check if file exists to determine if we need headers
        file_exists = os.path.exists(filename)
        
        with open(filename, mode="a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            
            # Write header if file is new
            if not file_exists:
                header = ['SKU'] + POSTCODES
                writer.writerow(header)
            
            # Write data
            for sku, pc_data in results.items():
                row = [sku] + [pc_data.get(pc, "") for pc in POSTCODES]
                writer.writerow(row)
                
        logging.info(f"Results saved to {filename}")
        
    except Exception as e:
        logging.error(f"Error saving results: {e}")

# ------------------- MAIN -------------------

def get_test_skus():
    """Get a list of test SKUs - modify this based on your data source"""
    
    # Check if we have any bestseller CSV files
    import glob
    csv_files = glob.glob('./best_seller_*.csv')
    
    if csv_files:
        logging.info(f"Found {len(csv_files)} bestseller CSV files")
        
        all_skus = []
        for file in csv_files[:2]:  # Only process first 2 files on Heroku
            try:
                df_temp = pd.read_csv(file, header=None)
                
                # Extract SKUs from all columns
                skus_from_file = []
                for col in df_temp.columns:
                    skus_in_col = df_temp[col].dropna().astype(str).str.strip()
                    skus_in_col = skus_in_col[skus_in_col != '']
                    skus_from_file.extend(skus_in_col.tolist())
                
                if skus_from_file:
                    all_skus.extend(skus_from_file)
                    logging.info(f"Loaded {len(skus_from_file)} SKUs from {file}")
                    
            except Exception as e:
                logging.warning(f"Could not read {file}: {e}")
        
        # Remove duplicates and return limited set for Heroku
        unique_skus = list(set(all_skus))
        return unique_skus[:BATCH_SIZE]  # Limit batch size
    
    else:
        # Fallback to test SKUs
        logging.info("No CSV files found, using test SKUs")
        return ["B0BKL5BCK7", "B08N5WRWNW", "B07H8QMZQV"]

def main():
    logging.info("Starting postcode availability scraper...")
    
    # Get SKUs to process
    sku_list = get_test_skus()
    
    if not sku_list:
        logging.error("No SKUs to process!")
        return
    
    logging.info(f"Processing {len(sku_list)} SKUs...")
    
    # Set up driver
    driver = setup_driver(headless=True)
    
    try:
        processed_count = 0
        
        for sku in sku_list:
            try:
                result = scrape_sku(driver, sku, POSTCODES)
                
                if result:
                    save_results_to_csv(result, SCRAPED_CSV)
                    processed_count += 1
                    
                    logging.info(f"Progress: {processed_count}/{len(sku_list)} SKUs completed")
                else:
                    logging.warning(f"No results for SKU: {sku}")
                    
            except Exception as e:
                logging.error(f"Error processing SKU {sku}: {e}")
                continue
        
        logging.info(f"Postcode scraper completed! Processed {processed_count} SKUs successfully.")
        
    except Exception as e:
        logging.error(f"Fatal error in postcode scraper: {e}")
        raise
        
    finally:
        try:
            driver.quit()
        except:
            pass

if __name__ == "__main__":
    main()