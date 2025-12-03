"""
Automatic training history visualization
"""
import os
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime


def plot_training_history(history, lane_num, version, test_mae, test_mse, save_path=None, model_type="lstm"):
    """
    Create and save training history visualization.

    Args:
        history: Keras training history object or dict
        lane_num: Lane number (1 or 2)
        version: Model version number
        test_mae: Test MAE score
        test_mse: Test MSE score
        save_path: Optional custom save path
        model_type: Model type (e.g., "lstm", "transformer") for filename

    Returns:
        str: Path to saved plot
    """
    # Extract history dict if it's a History object
    if hasattr(history, 'history'):
        history_dict = history.history
    else:
        history_dict = history

    # Create figure with 2 subplots
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 5))

    epochs = range(1, len(history_dict['loss']) + 1)

    # Plot 1: Loss
    ax1.plot(epochs, history_dict['loss'], 'b-', label='Training Loss', linewidth=2)
    ax1.plot(epochs, history_dict['val_loss'], 'r-', label='Validation Loss', linewidth=2)
    ax1.set_title(f'Model Loss - Lane {lane_num} v{version:03d}', fontsize=14, fontweight='bold')
    ax1.set_xlabel('Epoch', fontsize=12)
    ax1.set_ylabel('Loss (MSE)', fontsize=12)
    ax1.legend(loc='upper right', fontsize=10)
    ax1.grid(True, alpha=0.3)

    # Add final loss values as text
    final_train_loss = history_dict['loss'][-1]
    final_val_loss = history_dict['val_loss'][-1]
    ax1.text(0.02, 0.98, f'Final Training Loss: {final_train_loss:.4f}',
             transform=ax1.transAxes, fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    ax1.text(0.02, 0.88, f'Final Val Loss: {final_val_loss:.4f}',
             transform=ax1.transAxes, fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='lightcoral', alpha=0.5))

    # Plot 2: MAE
    ax2.plot(epochs, history_dict['mae'], 'b-', label='Training MAE', linewidth=2)
    ax2.plot(epochs, history_dict['val_mae'], 'r-', label='Validation MAE', linewidth=2)
    ax2.set_title(f'Model MAE - Lane {lane_num} v{version:03d}', fontsize=14, fontweight='bold')
    ax2.set_xlabel('Epoch', fontsize=12)
    ax2.set_ylabel('MAE (km/h)', fontsize=12)
    ax2.legend(loc='upper right', fontsize=10)
    ax2.grid(True, alpha=0.3)

    # Add final MAE values as text
    final_train_mae = history_dict['mae'][-1]
    final_val_mae = history_dict['val_mae'][-1]
    ax2.text(0.02, 0.98, f'Final Training MAE: {final_train_mae:.2f} km/h',
             transform=ax2.transAxes, fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
    ax2.text(0.02, 0.88, f'Final Val MAE: {final_val_mae:.2f} km/h',
             transform=ax2.transAxes, fontsize=10, verticalalignment='top',
             bbox=dict(boxstyle='round', facecolor='lightcoral', alpha=0.5))

    # Add test results at the bottom
    fig.text(0.5, 0.02,
             f'Test Results: MSE = {test_mse:.4f}, MAE = {test_mae:.2f} km/h | '
             f'Trained: {datetime.now().strftime("%Y-%m-%d %H:%M")}',
             ha='center', fontsize=11, fontweight='bold',
             bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.7))

    plt.tight_layout(rect=[0, 0.05, 1, 1])  # Make room for bottom text

    # Save plot
    if save_path is None:
        save_dir = "results/training_history"
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir,
                                 f"lane{lane_num}_{model_type}_v{version:03d}_mae_{test_mae:.2f}.png")

    plt.savefig(save_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    print(f"Training history plot saved: {save_path}")
    return save_path


def create_training_summary(lane_num, version, history, test_results, save_path=None):
    """
    Create a text summary of training results.

    Args:
        lane_num: Lane number
        version: Model version
        history: Training history dict
        test_results: Dict with test metrics
        save_path: Optional custom save path

    Returns:
        str: Path to saved summary file
    """
    if save_path is None:
        save_dir = f"models/lane{lane_num}/metadata"
        os.makedirs(save_dir, exist_ok=True)
        save_path = os.path.join(save_dir, f"model_v{version:03d}_summary.txt")

    # Extract history dict if needed
    if hasattr(history, 'history'):
        history_dict = history.history
    else:
        history_dict = history

    with open(save_path, 'w') as f:
        f.write("=" * 80 + "\n")
        f.write(f"TRAINING SUMMARY - Lane {lane_num} Model v{version:03d}\n")
        f.write("=" * 80 + "\n\n")

        f.write(f"Training Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

        f.write("TRAINING RESULTS:\n")
        f.write("-" * 40 + "\n")
        f.write(f"  Epochs Trained: {len(history_dict['loss'])}\n")
        f.write(f"  Final Training Loss: {history_dict['loss'][-1]:.4f}\n")
        f.write(f"  Final Training MAE:  {history_dict['mae'][-1]:.2f} km/h\n")
        f.write(f"  Final Val Loss:      {history_dict['val_loss'][-1]:.4f}\n")
        f.write(f"  Final Val MAE:       {history_dict['val_mae'][-1]:.2f} km/h\n\n")

        f.write("TEST RESULTS:\n")
        f.write("-" * 40 + "\n")
        f.write(f"  Test MSE: {test_results['mse']:.4f}\n")
        f.write(f"  Test MAE: {test_results['mae']:.2f} km/h\n\n")

        f.write("BEST VALIDATION PERFORMANCE:\n")
        f.write("-" * 40 + "\n")
        best_val_epoch = history_dict['val_loss'].index(min(history_dict['val_loss'])) + 1
        f.write(f"  Best Epoch: {best_val_epoch}\n")
        f.write(f"  Best Val Loss: {min(history_dict['val_loss']):.4f}\n")
        f.write(f"  Best Val MAE:  {min(history_dict['val_mae']):.2f} km/h\n\n")

        f.write("=" * 80 + "\n")

    print(f"Training summary saved: {save_path}")
    return save_path
