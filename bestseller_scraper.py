# bestseller_scraper.py - Heroku compatible version (single-threaded)
from parsel import Selector
import csv
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from datetime import date
import logging
import time
import os

# Use our Heroku-compatible driver
from heroku_driver import setup_driver

d = date.today().strftime('%Y%m%d')

def get_details(url, driver, cat_name):
    """Extract product details from a bestseller page"""
    try:
        logging.info(f"Processing URL: {url}")
        driver.get(url)
        
        # Wait for page to load
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.XPATH, '//ol[contains(@class, "p13n-gridRow")]'))
        )

        more = True
        total_processed = 0
        max_items = int(os.environ.get('MAX_ITEMS_PER_PAGE', '100'))  # Limit items per page for Heroku
        
        while more and total_processed < max_items:
            try:
                cards = driver.find_elements(By.XPATH, '//ol[contains(@class, "p13n-gridRow")]/li')
                current_total = len(cards)
                
                if current_total == 0:
                    logging.warning(f"No items found on page: {url}")
                    break
                
                logging.info(f"Found {current_total} items on page")

                # Scroll to load more items
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(3)  # Wait for content to load
                
                # Check for new items
                new_cards = driver.find_elements(By.XPATH, '//ol[contains(@class, "p13n-gridRow")]/li')
                new_total = len(new_cards)
                
                logging.info(f"After scroll: {new_total} items")
                
                # Stop if no new items loaded or reached max
                if current_total == new_total or new_total >= max_items:
                    more = False
                    
                total_processed = new_total
                
            except Exception as e:
                logging.error(f"Error during scrolling: {e}")
                break

        # Extract ASINs from the page
        response = Selector(driver.page_source)
        asins = response.xpath('//ol[contains(@class, "p13n-gridRow")]/li/span/div/div/div/@data-asin').getall()
        
        # Filter out empty ASINs
        valid_asins = [asin for asin in asins if asin and asin.strip()]
        
        logging.info(f"Extracted {len(valid_asins)} valid ASINs from {cat_name}")

        # Save to CSV
        output_file = f'best_seller_{cat_name}_{d}.csv'
        with open(output_file, 'a', newline='', encoding='utf8', errors='ignore') as f:
            writer = csv.writer(f)
            for sku in valid_asins:
                writer.writerow([sku])

        # Try to find next page
        next_page = response.xpath('//ul/li[@class="a-last"]/a/@href').get()
        if next_page and len(valid_asins) > 0:  # Only continue if we got results
            next_url = f"https://www.amazon.com.au{next_page}"
            logging.info(f"Moving to next page: {next_url}")
            time.sleep(2)  # Delay between pages
            get_details(next_url, driver, cat_name)
        else:
            logging.info(f"No more pages for category: {cat_name}")
            
    except Exception as e:
        logging.error(f"Error processing {url}: {e}")

def get_subsubcat(url, driver, cat_name):
    """Get subcategory details"""
    try:
        logging.info(f"Processing subcategory: {url}")
        driver.get(url)
        
        response = Selector(driver.page_source)
        subsubcats = response.xpath('//ul[@role="group"]/li/span/a/@href').getall()
        
        logging.info(f"Found {len(subsubcats)} sub-subcategories")
        
        if subsubcats:
            # Process only first few subcategories to avoid memory issues on Heroku
            max_subsubcats = int(os.environ.get('MAX_SUBSUBCATS', '3'))
            for i, subsubcat in enumerate(subsubcats[:max_subsubcats]):
                subsubcat_url = f"https://www.amazon.com.au{subsubcat}"
                logging.info(f"Processing sub-subcategory {i+1}/{min(len(subsubcats), max_subsubcats)}")
                get_details(subsubcat_url, driver, cat_name)
                time.sleep(1)  # Brief delay between subcategories
        else:
            # If no subcategories, process this URL directly
            get_details(url, driver, cat_name)
            
    except Exception as e:
        logging.error(f"Error processing subcategory {url}: {e}")

def get_subcat(url_info, driver):
    """Get subcategory information"""
    cat_name, url = url_info
    
    logging.info(f"Processing main category: {cat_name}")
    
    try:
        driver.get(url)
        
        response = Selector(driver.page_source)
        subcats = response.xpath('//ul[@role="group"]/li/span/a/@href').getall()
        
        logging.info(f"Found {len(subcats)} subcategories for {cat_name}")
        
        if subcats:
            # Process only first few subcategories to avoid memory issues
            max_subcats = int(os.environ.get('MAX_SUBCATS', '2'))
            for i, subcat in enumerate(subcats[:max_subcats]):
                subcat_url = f"https://www.amazon.com.au{subcat}"
                logging.info(f"Processing subcategory {i+1}/{min(len(subcats), max_subcats)}")
                get_subsubcat(subcat_url, driver, cat_name)
                time.sleep(2)  # Delay between subcategories
        else:
            # If no subcategories, process main URL directly
            get_details(url, driver, cat_name)
            
    except Exception as e:
        logging.error(f"Error processing category {cat_name}: {e}")

def main():
    """Main function for bestseller scraper"""
    logging.info("Starting bestseller categories scraper...")
    
    # Reduced list for Heroku to avoid memory issues
    url_list = [
        ['Baby', 'https://www.amazon.com.au/gp/bestsellers/baby-products/ref=zg_bs_nav_baby-products_0'], 
        ['Beauty', 'https://www.amazon.com.au/gp/bestsellers/beauty/ref=zg_bs_nav_beauty_0'],
        ['Books', 'https://www.amazon.com.au/gp/bestsellers/books/ref=zg_bs_nav_books_0'],
        ['Electronics', 'https://www.amazon.com.au/gp/bestsellers/electronics/ref=zg_bs_nav_electronics_0'],
        ['Home', 'https://www.amazon.com.au/gp/bestsellers/home/ref=zg_bs_nav_home_0']
    ]
    
    # Get which category to process from environment variable (for targeted runs)
    target_category = os.environ.get('TARGET_CATEGORY', '')
    if target_category:
        url_list = [item for item in url_list if item[0].lower() == target_category.lower()]
        if not url_list:
            logging.error(f"Category '{target_category}' not found!")
            return
    
    # Limit to first category for Heroku memory constraints
    if os.environ.get('DYNO'):  # Running on Heroku
        url_list = url_list[:1]
        logging.info("Running on Heroku - processing only first category")
    
    logging.info(f"Processing {len(url_list)} categories")
    
    # Set up single driver (no threading for Heroku)
    driver = setup_driver(headless=True)
    
    try:
        for i, url_info in enumerate(url_list):
            cat_name = url_info[0]
            logging.info(f"Starting category {i+1}/{len(url_list)}: {cat_name}")
            
            # Create output file for this category
            output_file = f'best_seller_{cat_name}_{d}.csv'
            with open(output_file, 'w', newline='', encoding='utf8', errors='ignore') as f:
                writer = csv.writer(f)
                # No header needed, just SKUs
                pass
            
            try:
                get_subcat(url_info, driver)
                logging.info(f"Completed category: {cat_name}")
                
                # Small delay between categories
                time.sleep(5)
                
            except Exception as e:
                logging.error(f"Error processing category {cat_name}: {e}")
                continue
                
    except Exception as e:
        logging.error(f"Fatal error in bestseller scraper: {e}")
        raise
        
    finally:
        try:
            driver.quit()
        except:
            pass
    
    logging.info("Bestseller scraper completed!")

if __name__ == "__main__":
    main()