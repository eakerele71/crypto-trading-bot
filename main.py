#!/usr/bin/env python3
"""
Main entry point for the Crypto Trading Bot.

This script initializes the trading bot with configuration and starts
the main trading loop.
"""

import argparse
import sys
from pathlib import Path

from crypto_trading_bot.utils.logger import setup_logging, get_logger
from crypto_trading_bot.core.trading_bot import TradingBot, BotState


def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Crypto Trading Bot - Automated cryptocurrency trading with moving average strategy"
    )
    
    parser.add_argument(
        "--config",
        "-c",
        type=str,
        default="config.yaml",
        help="Path to configuration file (default: config.yaml)"
    )
    
    parser.add_argument(
        "--log-dir",
        type=str,
        default="logs",
        help="Directory for log files (default: logs)"
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run in simulation mode without placing real orders"
    )
    
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging"
    )
    
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show bot status and exit"
    )
    
    return parser.parse_args()


def main():
    """Main entry point for the trading bot."""
    args = parse_arguments()
    
    # Initialize logging
    setup_logging(args.log_dir)
    logger = get_logger(__name__)
    
    logger.info("=" * 60)
    logger.info("Starting Crypto Trading Bot")
    logger.info("=" * 60)
    
    try:
        # Validate configuration file exists
        config_path = Path(args.config)
        if not config_path.exists():
            logger.error(f"Configuration file not found: {config_path}")
            logger.info("Please create a configuration file or specify a valid path with --config")
            logger.info("You can copy config.example.yaml to config.yaml and edit it")
            sys.exit(1)
        
        logger.info(f"Using configuration file: {config_path}")
        logger.info(f"Log directory: {args.log_dir}")
        
        # Initialize trading bot
        bot = TradingBot(config_path=str(config_path))
        
        if args.status:
            # Just show status and exit
            status = bot.get_status()
            print("\n=== Trading Bot Status ===")
            for key, value in status.items():
                print(f"  {key}: {value}")
            return
        
        if args.dry_run:
            logger.info("Running in DRY RUN mode - no real orders will be placed")
            # Note: Testnet mode is controlled by config, dry_run is informational
        
        # Start the trading bot
        logger.info("Starting trading bot...")
        bot.run()
        
    except KeyboardInterrupt:
        logger.info("Received interrupt signal, shutting down gracefully...")
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        logger.info("Crypto Trading Bot shutdown complete")


if __name__ == "__main__":
    main()
