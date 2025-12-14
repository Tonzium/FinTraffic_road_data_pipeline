#!/usr/bin/env python3
"""
Sequential LSTM Model Training Script

Trains LSTM models in sequence:
1. Speed models (both lanes)
2. Volume models (both lanes)

Usage:
    python train_all_lstm.py
    python train_all_lstm.py --lane 1  # Train only lane 1
    python train_all_lstm.py --skip-speed  # Skip speed training
    python train_all_lstm.py --skip-volume  # Skip volume training
"""
import subprocess
import sys
import argparse
from datetime import datetime

def run_training_script(script_name, description):
    """Run a training script and handle errors."""
    print("\n" + "="*80)
    print(f"STARTING: {description}")
    print(f"Script: {script_name}")
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*80 + "\n")

    try:
        # Run the script
        result = subprocess.run(
            [sys.executable, script_name],
            check=True,
            capture_output=False,  # Show output in real-time
            text=True
        )

        print("\n" + "="*80)
        print(f"✓ COMPLETED: {description}")
        print("="*80 + "\n")
        return True

    except subprocess.CalledProcessError as e:
        print("\n" + "="*80)
        print(f"✗ FAILED: {description}")
        print(f"Error code: {e.returncode}")
        print("="*80 + "\n")
        return False
    except KeyboardInterrupt:
        print("\n\n⚠ Training interrupted by user (Ctrl+C)")
        return False
    except Exception as e:
        print(f"\n✗ Unexpected error: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Train all LSTM models sequentially")
    parser.add_argument('--lane', type=int, choices=[1, 2],
                        help='Train only specific lane (default: both lanes)')
    parser.add_argument('--skip-speed', action='store_true',
                        help='Skip speed model training')
    parser.add_argument('--skip-volume', action='store_true',
                        help='Skip volume model training')

    args = parser.parse_args()

    start_time = datetime.now()

    print("\n" + "="*80)
    print("LSTM MODEL TRAINING SEQUENCE")
    print("="*80)
    print(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.lane:
        print(f"Lane: {args.lane}")
    else:
        print("Lane: Both (1 and 2)")
    print("="*80)

    results = {}

    # Train Speed Models
    if not args.skip_speed:
        success = run_training_script(
            'train_lstm_speed.py',
            'LSTM Speed Model Training'
        )
        results['Speed'] = 'Success' if success else 'Failed'

        if not success:
            print("\nSpeed model training failed. Continue with volume training? (y/n): ", end='')
            response = input().strip().lower()
            if response != 'y':
                print("Training aborted.")
                return
    else:
        print("\n⏭ Skipping speed model training")
        results['Speed'] = 'Skipped'

    # Train Volume Models
    if not args.skip_volume:
        success = run_training_script(
            'train_lstm_volume.py',
            'LSTM Volume Model Training'
        )
        results['Volume'] = 'Success' if success else 'Failed'
    else:
        print("\n⏭ Skipping volume model training")
        results['Volume'] = 'Skipped'

    # Summary
    end_time = datetime.now()
    duration = end_time - start_time

    print("\n" + "="*80)
    print("TRAINING SUMMARY")
    print("="*80)
    print(f"Start time:  {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"End time:    {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Duration:    {duration}")
    print("\nResults:")
    for model_type, status in results.items():
        symbol = "✓" if status == "Success" else ("⏭" if status == "Skipped" else "✗")
        print(f"  {symbol} {model_type}: {status}")
    print("="*80 + "\n")


if __name__ == "__main__":
    main()
