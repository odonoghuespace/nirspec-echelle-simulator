#!/usr/bin/env python3
"""
Qt Platform Setup Utility for PyQt5 Applications

This module provides cross-platform Qt plugin path configuration to resolve
common issues with conda/pip mixed environments where Qt platform plugins
may not be found.

Usage:
    Import this at the TOP of your PyQt5 application, BEFORE any Qt imports:
    
    import sys
    import os
    # Must be first - fixes Qt plugin paths before PyQt5 is imported
    from gui.qt_setup import setup_qt_plugins
    setup_qt_plugins()
    
    # Now import PyQt5
    from PyQt5.QtWidgets import QApplication
"""

import sys
import os


def setup_qt_plugins():
    """
    Configure Qt plugin paths for PyQt5 applications.
    
    Handles conda/pip mixed environments by checking multiple locations:
    1. PyQt5's bundled Qt plugins (pip's PyQt5-Qt5 package)
    2. Conda's Library/plugins directory
    
    Sets both QT_PLUGIN_PATH and QT_QPA_PLATFORM_PLUGIN_PATH environment
    variables to ensure the Qt platform plugins are found.
    """
    try:
        import site
        qt_plugin_paths = []
        
        # Check PyQt5's bundled Qt plugins first (from pip's PyQt5-Qt5 package)
        possible_paths = []
        try:
            possible_paths.extend(site.getsitepackages())
        except Exception:
            pass
        try:
            user_site = site.getusersitepackages()
            if user_site:
                possible_paths.append(user_site)
        except Exception:
            pass
        
        # Also check common locations directly (Windows/Linux variations)
        possible_paths.extend([
            os.path.join(sys.prefix, 'Lib', 'site-packages'),
            os.path.join(sys.prefix, 'lib', 'site-packages'),
            os.path.join(sys.prefix, 'lib', f'python{sys.version_info.major}.{sys.version_info.minor}', 'site-packages'),
        ])
        
        for sp in possible_paths:
            if sp:
                pyqt_path = os.path.join(sp, 'PyQt5', 'Qt5', 'plugins')
                if os.path.exists(pyqt_path):
                    qt_plugin_paths.append(pyqt_path)
        
        # Fall back to conda Library plugins (Windows conda environments)
        qt_plugin_paths.extend([
            os.path.join(os.path.dirname(sys.executable), 'Library', 'plugins'),
            os.path.join(sys.prefix, 'Library', 'plugins'),
        ])
        
        # Set environment variables for the first valid path found
        for qt_path in qt_plugin_paths:
            if os.path.exists(qt_path):
                os.environ['QT_PLUGIN_PATH'] = qt_path
                platforms_path = os.path.join(qt_path, 'platforms')
                if os.path.exists(platforms_path):
                    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = platforms_path
                break
                
    except Exception:
        # Silently ignore errors - Qt may still work with system defaults
        pass


# Auto-setup when imported
setup_qt_plugins()
