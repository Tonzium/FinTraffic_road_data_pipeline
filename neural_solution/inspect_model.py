#!/usr/bin/env python3
"""
This is just a tool !

Quickly check what models are available !

Usage:
    python inspect_model.py --lane 1                           # Show all models for lane 1
    python inspect_model.py --lane 1 --prefix model            # Show specific model type
    python inspect_model.py --model models/lane1/model_v001_mae_0.07.keras  # Inspect specific file
"""
import os
import json
import glob
import argparse
from pathlib import Path

def get_model_info_from_metadata(lane_num, prefix, version):
    """Load model metadata and extract key information."""
    metadata_file = f"models/lane{lane_num}/metadata/{prefix}_v{version:03d}_metadata.json"

    if not os.path.exists(metadata_file):
        return None

    with open(metadata_file, 'r') as f:
        metadata = json.load(f)

    return metadata

def infer_model_type_from_prefix(prefix):
    """Infer model type from prefix name."""
    if 'volume' in prefix.lower():
        return 'VOLUME'
    elif 'speed' in prefix.lower():
        return 'SPEED'
    elif prefix in ['model', 'transformer_model']:
        # Convention: models without 'volume' in name predict speed
        return 'SPEED (inferred)'
    else:
        return 'UNKNOWN'

def parse_model_filename(filename):
    """Parse model filename to extract components."""
    basename = os.path.basename(filename)

    # Remove .keras extension
    name_without_ext = basename.replace('.keras', '')

    # Try to extract version and MAE
    # Format: {prefix}_v{version}_mae_{mae}.keras
    parts = name_without_ext.split('_v')
    if len(parts) != 2:
        return None, None, None

    prefix = parts[0]
    rest = parts[1]

    # Extract version
    version_part = rest.split('_')[0]
    try:
        version = int(version_part)
    except:
        return prefix, None, None

    # Extract MAE
    mae = None
    if '_mae_' in rest:
        try:
            mae = float(rest.split('_mae_')[1])
        except:
            pass

    return prefix, version, mae

def list_models_for_lane(lane_num, prefix_filter=None):
    """List all models for a lane with their types."""
    model_dir = f"models/lane{lane_num}"

    if not os.path.exists(model_dir):
        print(f"Error: Directory {model_dir} not found")
        return

    # Find all .keras files
    if prefix_filter:
        pattern = os.path.join(model_dir, f"{prefix_filter}_v*.keras")
    else:
        pattern = os.path.join(model_dir, "*.keras")

    model_files = glob.glob(pattern)
    model_files.sort()

    if not model_files:
        print(f"No models found in {model_dir}")
        if prefix_filter:
            print(f"  (with prefix filter: {prefix_filter})")
        return

    print(f"\n{'='*80}")
    print(f"Models in Lane {lane_num}")
    if prefix_filter:
        print(f"Filter: {prefix_filter}")
    print(f"{'='*80}\n")

    for model_file in model_files:
        inspect_specific_model(model_file, lane_num)
        print()

def inspect_specific_model(model_path, lane_num=None):
    """Inspect a specific model file."""
    if not os.path.exists(model_path):
        print(f"Error: Model not found: {model_path}")
        return

    basename = os.path.basename(model_path)

    # Parse filename
    prefix, version, mae = parse_model_filename(model_path)

    if not prefix or version is None:
        print(f"[WARN]  {basename}")
        print(f"    Unable to parse filename")
        return

    # Infer lane if not provided
    if lane_num is None:
        if 'lane1' in model_path:
            lane_num = 1
        elif 'lane2' in model_path:
            lane_num = 2

    # Try to load metadata
    metadata = None
    if lane_num:
        metadata = get_model_info_from_metadata(lane_num, prefix, version)

    # Determine model type
    if metadata and 'type' in metadata:
        model_type = metadata['type'].upper()
        if 'volume' in model_type.lower():
            type_indicator = '[VOLUME]'
        else:
            type_indicator = '[SPEED ]'
    else:
        inferred_type = infer_model_type_from_prefix(prefix)
        if 'VOLUME' in inferred_type:
            type_indicator = '[VOLUME]'
        elif 'SPEED' in inferred_type:
            type_indicator = '[SPEED ]'
        else:
            type_indicator = '[UNKNWN]'

    # Architecture
    if 'transformer' in prefix.lower():
        architecture = 'Transformer'
    else:
        architecture = 'LSTM'

    # Print model info
    print(f"{type_indicator} | {architecture:12} | {basename}")
    print(f"    Prefix: {prefix}")
    print(f"    Version: v{version:03d}")

    if mae is not None:
        if 'VOLUME' in type_indicator:
            print(f"    MAE: {mae:.2f} vehicles")
        else:
            print(f"    MAE: {mae:.2f} km/h")

    if metadata:
        if 'num_stations' in metadata:
            print(f"    Stations: {metadata['num_stations']}")
        if 'timestamp' in metadata:
            timestamp = metadata['timestamp'][:19]  # Remove microseconds
            print(f"    Trained: {timestamp}")

    # File size
    size_mb = os.path.getsize(model_path) / (1024 * 1024)
    print(f"    Size: {size_mb:.2f} MB")

def main():
    parser = argparse.ArgumentParser(description="Inspect neural network models")
    parser.add_argument('--lane', type=int, choices=[1, 2], help='Lane number to inspect')
    parser.add_argument('--prefix', type=str, help='Filter by model prefix (e.g., "model", "volume_model")')
    parser.add_argument('--model', type=str, help='Inspect a specific model file')
    parser.add_argument('--all', action='store_true', help='Show all lanes')

    args = parser.parse_args()

    if args.model:
        # Inspect specific model
        inspect_specific_model(args.model)
    elif args.all:
        # Show all lanes
        for lane in [1, 2]:
            list_models_for_lane(lane, args.prefix)
    elif args.lane:
        # Show specific lane
        list_models_for_lane(args.lane, args.prefix)
    else:
        # Default: show lane 1
        print("Tip: Use --all to see both lanes, or --lane 2 for lane 2 only\n")
        list_models_for_lane(1, args.prefix)

if __name__ == "__main__":
    main()
