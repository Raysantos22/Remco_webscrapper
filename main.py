import os
import sys
import logging
import time
from datetime import date

# Configure logging for Heroku
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

def run_postcode_availability_scraper():
    """Run the postcode availability scraper from your first script"""
    try:
        logging.info("Starting postcode availability scraper...")
        
        # Import your cleaned postcode script
        from postcode_scraper import main as postcode_main
        postcode_main()
        
        logging.info("Postcode availability scraper completed successfully")
        return True
        
    except Exception as e:
        logging.error(f"Postcode availability scraper failed: {e}")
        return False

def run_delivery_eta_scraper():
    """Run the delivery ETA scraper from your second script"""
    try:
        logging.info("Starting delivery ETA scraper...")
        
        # Import your requests-based scraper
        from delivery_eta_scraper import main as eta_main
        eta_main()
        
        logging.info("Delivery ETA scraper completed successfully")
        return True
        
    except Exception as e:
        logging.error(f"Delivery ETA scraper failed: {e}")
        return False

def run_bestseller_scraper():
    """Run the bestseller categories scraper from your third script"""
    try:
        logging.info("Starting bestseller categories scraper...")
        
        # Import your bestseller scraper
        from bestseller_scraper import main as bestseller_main
        bestseller_main()
        
        logging.info("Bestseller categories scraper completed successfully")
        return True
        
    except Exception as e:
        logging.error(f"Bestseller categories scraper failed: {e}")
        return False

def main():
    """Main function - runs the scraper based on environment variable"""
    
    # Get scraper type from environment variable
    scraper_type = os.environ.get('SCRAPER_TYPE', 'postcode')
    
    logging.info(f"Starting scraper automation - Type: {scraper_type}")
    
    try:
        if scraper_type == 'postcode':
            success = run_postcode_availability_scraper()
        elif scraper_type == 'delivery_eta':
            success = run_delivery_eta_scraper()
        elif scraper_type == 'bestseller':
            success = run_bestseller_scraper()
        else:
            logging.error(f"Unknown scraper type: {scraper_type}")
            logging.info("Available types: postcode, delivery_eta, bestseller")
            sys.exit(1)
        
        if success:
            logging.info("Scraper completed successfully")
        else:
            logging.error("Scraper completed with errors")
            sys.exit(1)
            
    except KeyboardInterrupt:
        logging.info("Process interrupted by user")
        sys.exit(0)
    except Exception as e:
        logging.error(f"Unexpected error in main: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()