#!/usr/bin/env python3
"""
ThunderBird2 — Main Application Entry Point

Coordinates camera capture → view switching → multi-output encoding.

Usage:
    python src/main.py              # Run normally
    python src/main.py --config     # Print config summary
    python src/main.py --test       # Run self-tests
"""

import os
import sys
import time
import logging
import argparse
import signal
from typing import Optional

sys.path.insert(0, os.path.dirname(__file__))

import config
from camera_manager import CameraManager
from view_logic import ViewLogicEngine
from output_manager import OutputManager

# ============================================================================
# LOGGING SETUP
# ============================================================================

def setup_logging():
    """Configure logging for the application."""
    logger = logging.getLogger("ThunderBird2")
    logger.setLevel(config.LOG_LEVEL)
    
    formatter = logging.Formatter(
        "[%(asctime)s] %(name)s — %(levelname)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # File handler
    log_dir = config.LOG_DIR
    os.makedirs(log_dir, exist_ok=True)
    
    file_handler = logging.FileHandler(os.path.join(log_dir, "app.log"))
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger

logger = setup_logging()

# ============================================================================
# APPLICATION STATE
# ============================================================================

class ThunderBird2:
    """Main application controller."""
    
    def __init__(self):
        """Initialize the application."""
        self.camera_manager = CameraManager()
        self.view_logic = ViewLogicEngine()
        self.output_manager = OutputManager()
        
        self.detection = None
        
        self.is_running = False
        self.frame_count = 0
        
        logger.info("ThunderBird2 application initialized")
    
    def setup(self) -> bool:
        """
        Initialize all subsystems.
        
        Returns:
            True if setup successful, False otherwise
        """
        logger.info("Setting up subsystems...")
        
        # Detect cameras
        if not self.camera_manager.detect_cameras():
            logger.error("Failed to detect cameras")
            return False
        
        # In GStreamer mode, we always have exactly 3 cameras (Logitech + 2x Arducam)
        num_cameras = 3
        logger.info(f"Camera setup complete - {num_cameras} camera(s) detected")
        
        # Update ViewLogicEngine with actual camera count
        self.view_logic = ViewLogicEngine(num_cameras=num_cameras)
        
        # Setup keyboard input (POC and permanent manual override)
        from view_logic import KeyboardInputReader
        keyboard_reader = KeyboardInputReader(num_cameras=num_cameras)
        self.view_logic.set_input_reader(keyboard_reader)
        
        # Register callback for view changes
        self.view_logic.register_on_view_change(self._on_view_changed)
        logger.info("View logic setup complete with keyboard input")
        
        # Setup output manager (creates encoders, streams)
        logger.info("Output manager initialized")
        
        # Validate configuration
        is_valid, issues = config.validate_config()
        if not is_valid:
            for issue in issues:
                logger.warning(issue)
        
        logger.info("Setup complete")
        return True
    
    def start(self):
        """Start the application."""
        if self.is_running:
            logger.warning("Application already running")
            return
        
        logger.info("Starting ThunderBird2...")
        
        if not self.camera_manager.start():
            raise RuntimeError("Camera pipeline failed to start")
        self.view_logic.start()
        self.output_manager.start()
        
        if config.DETECTION_ENABLED:
            from object_detection import DetectionService
            self.detection = DetectionService(self.camera_manager.get_gst_manager(),
                                              on_alert_change=self._on_detection_alert)
            self.detection.start()
        
        self.is_running = True
        logger.info("ThunderBird2 started successfully")
    
    def stop(self):
        """Stop the application gracefully."""
        if not self.is_running:
            return
        
        logger.info("Stopping ThunderBird2...")
        
        if self.detection:
            self.detection.stop()
        self.camera_manager.stop()
        self.view_logic.stop()
        self.output_manager.stop()
        
        self.is_running = False
        logger.info("ThunderBird2 stopped")
    
    def run(self):
        """
        Main event loop - capture frames and route to outputs.
        
        Architecture:
        - GStreamer selects one compressed camera stream for all outputs.
        - Main loop: Sends frames to outputs, handles camera switching
        """
        logger.info("Entering main event loop")
        logger.info("GStreamer selected JPEG stream feeding outputs")
        
        try:
            frame_count = 0
            loop_count = 0
            last_active_camera = None
            last_stats_time = time.time()
            last_log_time = time.time()
            
            while self.is_running:
                if getattr(self.view_logic.input_reader, "quit_requested", False):
                    break
                loop_count += 1
                
                try:
                    # Get active camera
                    active_camera = self.view_logic.get_active_camera()
                    
                    # If camera changed, switch it everywhere
                    if active_camera != last_active_camera:
                        if not self.camera_manager.set_active_camera(active_camera):
                            time.sleep(0.05)
                            continue
                        last_active_camera = active_camera
                    
                    # Pull the selected camera JPEG
                    frame = self.camera_manager.get_frame(timeout=0.04)
                    
                    if frame is None:
                        # No frame yet, skip
                        time.sleep(0.002)
                        continue
                    
                    # Send frame to outputs
                    success = self.output_manager.send_frame(
                        frame,
                        1280,  # width
                        720,   # height
                        config.DEFAULT_FPS
                    )
                    
                    if not success:
                        continue
                    frame_count += 1
                    
                    # Log stats periodically
                    if frame_count > 0 and frame_count % 50 == 0:
                        elapsed = time.time() - last_stats_time
                        fps = 50 / elapsed if elapsed > 0 else 0
                        logger.info(f"Frame {frame_count} sent ({fps:.1f} fps) - active_camera={active_camera}")
                        last_stats_time = time.time()
                    
                    # Print stats every 300 frames (~10 seconds at 30fps)
                    if frame_count % 300 == 0:
                        self.output_manager.print_stats()
                
                except KeyboardInterrupt:
                    logger.info("Keyboard interrupt caught in loop")
                    raise
        
        except KeyboardInterrupt:
            logger.info("Received interrupt signal")
        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)
        finally:
            self.stop()
    
    def _on_detection_alert(self, camera_id, active, detections):
        """Log-only for now; on-screen warnings are a later step."""
        labels = ", ".join(sorted({d.label for d in detections})) or "-"
        role = config.DETECTION_CAMERA_ROLES.get(camera_id, f"camera {camera_id}")
        logger.info(f"Detection alert {'ON' if active else 'OFF'} [{role}]: {labels}")
    
    def _on_view_changed(self, view):
        """Callback when view mode changes."""
        logger.info(f"View changed to: {view.value}")

# ============================================================================
# SIGNAL HANDLERS
# ============================================================================

def setup_signal_handlers(app: ThunderBird2):
    """Setup signal handlers for graceful shutdown."""
    
    def signal_handler(signum, frame):
        logger.info(f"Received signal {signum}")
        app.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

# ============================================================================
# CLI & TESTING
# ============================================================================

def print_config_summary():
    """Print configuration summary."""
    print()
    print("=" * 70)
    print("ThunderBird2 Configuration Summary")
    print("=" * 70)
    print()
    
    print("Camera Configuration:")
    for key, val in config.get_camera_info().items():
        print(f"  {key}: {val}")
    
    print()
    print("Video Output Pipeline (priority order):")
    for i, output in enumerate(config.get_output_pipeline(), 1):
        print(f"  {i}. {output}")
    
    print()
    print("GPIO Pins (Octocoupler):")
    for pin_name, pin_num in config.OCTOCOUPLER_PINS.items():
        status = "CONFIGURED" if pin_num != -1 else "NOT YET WIRED"
        print(f"  {pin_name}: GPIO {pin_num} [{status}]")
    
    print()
    print("Configuration Status:")
    is_valid, issues = config.validate_config()
    if is_valid:
        print("  ✓ Configuration is valid")
    else:
        for issue in issues:
            print(f"  ! {issue}")
    
    print()
    print("=" * 70)

def run_tests():
    """Run self-tests."""
    print()
    print("=" * 70)
    print("ThunderBird2 Self-Tests")
    print("=" * 70)
    print()
    
    # Test 1: Config validation
    print("Test 1: Configuration validation... ", end="")
    is_valid, issues = config.validate_config()
    if is_valid:
        print("PASS")
    else:
        print("WARNINGS")
        for issue in issues:
            print(f"  - {issue}")
    
    # Test 2: Camera detection (import test)
    print("Test 2: Camera detection module... ", end="")
    try:
        from camera_detection import detect_cameras
        print("PASS")
    except Exception as e:
        print(f"FAIL: {e}")
    
    # Test 3: Camera manager
    print("Test 3: Camera manager module... ", end="")
    try:
        mgr = CameraManager()
        print("PASS")
    except Exception as e:
        print(f"FAIL: {e}")
    
    # Test 4: View logic
    print("Test 4: View logic module... ", end="")
    try:
        logic = ViewLogicEngine()
        print("PASS")
    except Exception as e:
        print(f"FAIL: {e}")
    
    # Test 5: Output manager
    print("Test 5: Output manager module... ", end="")
    try:
        output = OutputManager()
        print("PASS")
    except Exception as e:
        print(f"FAIL: {e}")
    
    print()
    print("=" * 70)

# ============================================================================
# ENTRY POINT
# ============================================================================

def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="ThunderBird2 — Camera Controller for Nissan Atlas"
    )
    parser.add_argument(
        "--config",
        action="store_true",
        help="Print configuration summary and exit"
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run self-tests and exit"
    )
    
    args = parser.parse_args()
    
    if args.config:
        print_config_summary()
        return 0
    
    if args.test:
        run_tests()
        return 0
    
    # Run the application
    app = ThunderBird2()
    
    # Setup signal handlers
    setup_signal_handlers(app)
    
    # Initialize
    if not app.setup():
        logger.error("Setup failed")
        return 1
    
    # Start and run
    app.start()
    app.run()
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
