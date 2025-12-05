"""
Model versioning and management utilities
"""
import os
import json
import glob
from datetime import datetime


def get_next_model_version(lane_num, prefix="model"):
    """
    Get the next available model version number for a lane.

    Args:
        lane_num: Lane number (1 or 2)
        prefix: Model filename prefix (default: "model")

    Returns:
        int: Next version number
    """
    model_dir = f"models/lane{lane_num}"

    # Find all existing model files
    pattern = os.path.join(model_dir, f"{prefix}_v*.keras")
    existing_models = glob.glob(pattern)

    if not existing_models:
        return 1

    # Extract version numbers
    versions = []
    for model_path in existing_models:
        basename = os.path.basename(model_path)
        # Extract version from filename like "model_v001_mae_2.34.keras"
        try:
            # Split by prefix to handle "volume_model_v..." vs "model_v..."
            # basename looks like "{prefix}_v{version}_..."
            version_part = basename.split(f"{prefix}_v")[1]
            version_str = version_part.split('_')[0]
            versions.append(int(version_str))
        except:
            continue

    if not versions:
        return 1

    return max(versions) + 1


def get_model_filename(lane_num, version, test_mae, prefix="model"):
    """
    Generate model filename with version and performance metrics.

    Args:
        lane_num: Lane number (1 or 2)
        version: Model version number
        test_mae: Test MAE score
        prefix: Model filename prefix (default: "model")

    Returns:
        str: Full path to model file
    """
    model_dir = f"models/lane{lane_num}"
    filename = f"{prefix}_v{version:03d}_mae_{test_mae:.2f}.keras"
    return os.path.join(model_dir, filename)


def save_model_metadata(lane_num, version, metadata, prefix="model"):
    """
    Save model training metadata to JSON file.

    Args:
        lane_num: Lane number
        version: Model version
        metadata: Dictionary with training info
        prefix: Model filename prefix (default: "model")
    """
    metadata_dir = f"models/lane{lane_num}/metadata"
    os.makedirs(metadata_dir, exist_ok=True)

    metadata_file = os.path.join(metadata_dir, f"{prefix}_v{version:03d}_metadata.json")

    # Add timestamp
    metadata['timestamp'] = datetime.now().isoformat()
    metadata['version'] = version
    metadata['lane'] = lane_num
    metadata['type'] = prefix

    with open(metadata_file, 'w') as f:
        json.dump(metadata, f, indent=2)

    print(f"Metadata saved: {metadata_file}")


def load_model_metadata(lane_num, version, prefix="model"):
    """Load model metadata from JSON file."""
    metadata_file = f"models/lane{lane_num}/metadata/{prefix}_v{version:03d}_metadata.json"

    if not os.path.exists(metadata_file):
        return None

    with open(metadata_file, 'r') as f:
        return json.load(f)


def get_latest_model(lane_num, prefix="model"):
    """
    Get the path to the latest model for a lane.

    Args:
        lane_num: Lane number
        prefix: Model filename prefix (default: "model")

    Returns:
        str: Path to latest model or None
    """
    model_dir = f"models/lane{lane_num}"
    pattern = os.path.join(model_dir, f"{prefix}_v*.keras")
    existing_models = glob.glob(pattern)

    if not existing_models:
        return None

    # Sort by modification time (most recent first)
    existing_models.sort(key=os.path.getmtime, reverse=True)
    return existing_models[0]