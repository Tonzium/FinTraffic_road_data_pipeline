#!/bin/bash
# Sequential Transformer Model Training Script
#
# Trains transformer models in sequence:
# 1. Speed models (both lanes)
# 2. Volume models (both lanes)
#
# Usage:
#   ./train_all_transformer.sh
#   ./train_all_transformer.sh --skip-speed
#   ./train_all_transformer.sh --skip-volume

set -e  # Exit on error

SKIP_SPEED=false
SKIP_VOLUME=false

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --skip-speed)
            SKIP_SPEED=true
            shift
            ;;
        --skip-volume)
            SKIP_VOLUME=true
            shift
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

START_TIME=$(date +%s)

echo ""
echo "================================================================================"
echo "TRANSFORMER MODEL TRAINING SEQUENCE"
echo "================================================================================"
echo "Start time: $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================================================================"

run_training() {
    local script=$1
    local description=$2

    echo ""
    echo "================================================================================"
    echo "STARTING: $description"
    echo "Script: $script"
    echo "Time: $(date '+%Y-%m-%d %H:%M:%S')"
    echo "================================================================================"
    echo ""

    if python "$script"; then
        echo ""
        echo "================================================================================"
        echo "✓ COMPLETED: $description"
        echo "================================================================================"
        return 0
    else
        echo ""
        echo "================================================================================"
        echo "✗ FAILED: $description"
        echo "================================================================================"
        return 1
    fi
}

declare -A results

# Train Speed Models
if [ "$SKIP_SPEED" = false ]; then
    if run_training "train_transformer_speed.py" "Transformer Speed Model"; then
        results[Speed]="Success"
    else
        results[Speed]="Failed"
        read -p "⚠ Speed model training failed. Continue with volume training? (y/n): " response
        if [ "$response" != "y" ]; then
            echo "Training aborted."
            exit 1
        fi
    fi
else
    echo ""
    echo "⏭ Skipping speed model training"
    results[Speed]="Skipped"
fi

# Train Volume Models
if [ "$SKIP_VOLUME" = false ]; then
    if run_training "train_transformer_volume.py" "Transformer Volume Model"; then
        results[Volume]="Success"
    else
        results[Volume]="Failed"
    fi
else
    echo ""
    echo "⏭ Skipping volume model training"
    results[Volume]="Skipped"
fi

# Summary
END_TIME=$(date +%s)
DURATION=$((END_TIME - START_TIME))
HOURS=$((DURATION / 3600))
MINUTES=$(((DURATION % 3600) / 60))
SECONDS=$((DURATION % 60))

echo ""
echo "================================================================================"
echo "TRAINING SUMMARY"
echo "================================================================================"
echo "Duration: ${HOURS}h ${MINUTES}m ${SECONDS}s"
echo ""
echo "Results:"
for model in "${!results[@]}"; do
    status="${results[$model]}"
    case $status in
        Success)
            echo "  ✓ $model: $status"
            ;;
        Skipped)
            echo "  ⏭ $model: $status"
            ;;
        *)
            echo "  ✗ $model: $status"
            ;;
    esac
done
echo "================================================================================"
echo ""
