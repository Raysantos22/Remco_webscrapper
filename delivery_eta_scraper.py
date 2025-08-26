# delivery_eta_scraper.py - Heroku compatible version
import random
import requests
from parsel import Selector
import csv
from datetime import date
import pandas as pd
import time
import logging
import os

today = date.today().strftime('%Y%m%d')

def get_session():
    """Create requests session with proper headers and proxy"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0",
    }

    # Get proxy settings from environment variables (set in Heroku config)
    proxy_user = os.environ.get('PROXY_USER', 'amazonemega')
    proxy_pass = os.environ.get('PROXY_PASS', 'VQd40aV1joC7rizcab')
    proxy_host = os.environ.get('PROXY_HOST', 'au.decodo.com')
    proxy_port = os.environ.get('PROXY_PORT', '30000')

    session = requests.Session()
    session.headers.update(headers)
    
    # Only use proxy if credentials are provided
    if proxy_user and proxy_pass:
        proxy_url = f"http://{proxy_user}:{proxy_pass}@{proxy_host}:{proxy_port}"
        proxies = {
            "http": proxy_url,
            "https": proxy_url,
        }
        session.proxies.update(proxies)
        logging.info("Using proxy configuration")
    else:
        logging.info("No proxy configuration found, using direct connection")

    return session

def scrape_delivery_info(sku_list):
    """Scrape delivery information for a list of SKUs"""
    session = get_session()
    results = []
    
    logging.info(f"Processing {len(sku_list)} SKUs for delivery information")
    
    # Create output file with headers if it doesn't exist
    output_file = f'delivery_eta_results_{today}.csv'
    if not os.path.exists(output_file):
        with open(output_file, 'w', newline='', encoding='utf8') as f:
            writer = csv.writer(f)
            writer.writerow(['sku', 'free_delivery_eta', 'fastest_delivery_eta', 'delivery_provider', 'scrape_date'])

    processed_count = 0
    
    for sku in sku_list:
        try:
            url = f"https://www.amazon.com.au/dp/{sku}?th=1&rh=p_n_shipping_option-bin%3A3242350011B0CBLQQQTZ"
            logging.info(f"Processing SKU: {sku}")
            
            response = session.get(url, timeout=30)
            
            if response.status_code == 200:
                selector = Selector(text=response.text)
                
                # Extract delivery information
                free_delivery_eta = (selector.xpath('//*[@data-csa-c-delivery-price="FREE"]/span/text()').get() or '').strip().replace('"', '')
                fastest_delivery_eta = (selector.xpath('//*[@data-csa-c-delivery-price="fastest"]/span/text()').get() or '').strip()
                delivery_provider = selector.xpath('//*[@data-csa-c-content-id="desktop-fulfiller-info"]/div/span[contains(@class, "offer-display-feature-text-message")]/text()').get() or ''

                # Save to CSV
                with open(output_file, 'a', newline='', encoding='utf8') as f:
                    writer = csv.writer(f)
                    writer.writerow([sku, free_delivery_eta, fastest_delivery_eta, delivery_provider, today])

                processed_count += 1
                logging.info(f"Successfully processed {sku} ({processed_count}/{len(sku_list)})")
                
            else:
                logging.warning(f"Failed to retrieve data for SKU: {sku}, Status Code: {response.status_code}")
                # Write empty row for failed SKUs
                with open(output_file, 'a', newline='', encoding='utf8') as f:
                    writer = csv.writer(f)
                    writer.writerow([sku, '', '', '', today])

        except requests.exceptions.RequestException as e:
            logging.error(f"Network error processing SKU {sku}: {e}")
            with open(output_file, 'a', newline='', encoding='utf8') as f:
                writer = csv.writer(f)
                writer.writerow([sku, '', '', '', today])
                
        except Exception as e:
            logging.error(f"Unexpected error processing SKU {sku}: {e}")
            with open(output_file, 'a', newline='', encoding='utf8') as f:
                writer = csv.writer(f)
                writer.writerow([sku, '', '', '', today])

        # Add delay to avoid overwhelming the server
        delay = random.uniform(2, 4)  # Random delay between 2-4 seconds
        time.sleep(delay)

    logging.info(f"Delivery ETA scraping completed. Processed {processed_count} SKUs successfully.")
    return processed_count

def get_skus_to_check():
    """Get SKUs to check from various sources"""
    sku_list = []
    
    # Try to read from existing files
    possible_files = [
        'temu_to_check_20250805.csv',
        'best_seller_Baby_20250826.csv',  # Any bestseller files
        'get_postage_results.csv'  # From postcode scraper
    ]
    
    # Also check for any bestseller files
    import glob
    bestseller_files = glob.glob('./best_seller_*.csv')
    possible_files.extend(bestseller_files)
    
    for filename in possible_files:
        try:
            if os.path.exists(filename):
                logging.info(f"Reading SKUs from {filename}")
                
                # Try different column names that might contain SKUs
                df = pd.read_csv(filename, encoding='utf8')
                
                # Look for SKU column (case insensitive)
                sku_column = None
                for col in df.columns:
                    if col.upper() in ['SKU', 'ASIN', 'ID']:
                        sku_column = col
                        break
                
                if sku_column:
                    skus = df[sku_column].dropna().astype(str).str.strip().tolist()
                    skus = [sku for sku in skus if sku and sku != '']
                    sku_list.extend(skus)
                    logging.info(f"Found {len(skus)} SKUs in {filename}")
                    break  # Use first file that works
                else:
                    # Try reading as single column
                    df_no_header = pd.read_csv(filename, header=None)
                    skus = df_no_header[0].dropna().astype(str).str.strip().tolist()
                    skus = [sku for sku in skus if sku and sku != '']
                    if skus:
                        sku_list.extend(skus)
                        logging.info(f"Found {len(skus)} SKUs in {filename} (no header)")
                        break
                        
        except Exception as e:
            logging.warning(f"Could not read {filename}: {e}")
            continue
    
    # Fallback to test SKUs if no files found
    if not sku_list:
        logging.info("No input files found, using test SKUs")
        sku_list = ["B0BKL5BCK7", "B08N5WRWNW", "B07H8QMZQV"]
    
    # Remove duplicates and limit for Heroku
    unique_skus = list(set(sku_list))
    
    # Limit batch size for Heroku memory constraints
    batch_size = int(os.environ.get('BATCH_SIZE', '20'))
    return unique_skus[:batch_size]

def main():
    """Main function for delivery ETA scraper"""
    logging.info("Starting delivery ETA scraper...")
    
    # Get SKUs to process
    sku_list = get_skus_to_check()
    
    if not sku_list:
        logging.error("No SKUs found to process!")
        return
    
    logging.info(f"Processing {len(sku_list)} SKUs for delivery information")
    
    # Process SKUs
    processed_count = scrape_delivery_info(sku_list)
    
    logging.info(f"Delivery ETA scraper completed! Successfully processed {processed_count} SKUs.")

if __name__ == "__main__":
    main()