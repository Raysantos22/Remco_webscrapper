import os
import logging
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# Try to import undetected_chromedriver for local development
try:
    from undetected_chromedriver import Chrome, ChromeOptions
    UNDETECTED_AVAILABLE = True
except ImportError:
    UNDETECTED_AVAILABLE = False
    logging.warning("undetected_chromedriver not available, using standard Chrome driver")

def setup_driver(headless=True):
    """
    Setup Chrome driver for both Heroku and local environments
    """
    # Check if running on Heroku
    is_heroku = 'DYNO' in os.environ
    
    logging.info(f"Setting up driver - Heroku: {is_heroku}, Headless: {headless}")
    
    if is_heroku:
        # Heroku-specific setup with buildpacks
        logging.info("Using Heroku Chrome setup...")
        
        options = Options()
        
        # Essential Heroku Chrome options
        options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-extensions")
        options.add_argument("--disable-plugins")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--remote-debugging-port=9222")
        options.add_argument("--disable-web-security")
        options.add_argument("--disable-features=VizDisplayCompositor")
        
        # User agent
        USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/92.0.4515.159 Safari/537.36"
        options.add_argument(f"--user-agent={USER_AGENT}")
        
        # Set Chrome binary location from buildpack
        chrome_bin = os.environ.get("GOOGLE_CHROME_BIN")
        if chrome_bin:
            options.binary_location = chrome_bin
            logging.info(f"Chrome binary: {chrome_bin}")
        
        # Set ChromeDriver path from buildpack
        chromedriver_path = os.environ.get("CHROMEDRIVER_PATH")
        if chromedriver_path:
            logging.info(f"ChromeDriver path: {chromedriver_path}")
        
        # Create service with ChromeDriver path
        service = Service(chromedriver_path) if chromedriver_path else Service()
        
        # Use standard selenium webdriver for Heroku
        driver = webdriver.Chrome(service=service, options=options)
        
    else:
        # Local development setup
        logging.info("Using local Chrome setup...")
        
        USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/92.0.4515.159 Safari/537.36"
        
        if UNDETECTED_AVAILABLE:
            # Use undetected chrome for local development
            options = ChromeOptions()
            options.add_argument(f"--user-agent={USER_AGENT}")
            
            if headless:
                options.add_argument("--headless")
                options.add_argument("--disable-gpu")
            
            service = Service()
            driver = Chrome(service=service, options=options)
            
        else:
            # Fallback to standard Chrome
            options = Options()
            options.add_argument(f"--user-agent={USER_AGENT}")
            
            if headless:
                options.add_argument("--headless")
                options.add_argument("--disable-gpu")
                
            # Add some stability options for local testing
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            
            service = Service()
            driver = webdriver.Chrome(service=service, options=options)
    
    # Set timeouts
    driver.implicitly_wait(10)
    driver.set_page_load_timeout(30)
    
    logging.info("Driver setup completed successfully")
    return driver

# Backwards compatibility - use the same function name as your existing scripts
def setup_driver_for_heroku(headless=True):
    return setup_driver(headless)