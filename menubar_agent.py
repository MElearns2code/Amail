"""AI Email Agent — macOS Menu Bar App with popup chat panel.

Click the envelope icon to toggle a chat popup anchored below the menu bar.
"""

import os
import sys
import subprocess
import threading
import time
import rumps
from AppKit import (
    NSWindow, NSWindowStyleMaskBorderless, NSWindowStyleMaskTitled,
    NSWindowStyleMaskClosable, NSWindowStyleMaskResizable,
    NSWindowStyleMaskFullSizeContentView, NSBackingStoreBuffered,
    NSScreen, NSApp, NSPanel, NSFloatingWindowLevel,
    NSWindowAnimationBehaviorUtilityWindow, NSColor,
    NSStatusBar, NSFont, NSAttributedString, NSFontAttributeName,
    NSWindowCollectionBehaviorCanJoinAllSpaces,
    NSWindowCollectionBehaviorTransient,
)
from WebKit import WKWebView, WKWebViewConfiguration
from Foundation import NSURLRequest, NSURL, NSMakeRect, NSDictionary

_here = os.path.dirname(os.path.abspath(__file__))
PORT = 5050
URL = f"http://localhost:{PORT}"


class PopupPanel:
    """A floating panel that drops down from the menu bar icon."""

    def __init__(self):
        self.panel = None
        self.webview = None

    def create(self):
        w, h = 420, 620

        style = (
            NSWindowStyleMaskTitled
            | NSWindowStyleMaskClosable
            | NSWindowStyleMaskResizable
            | NSWindowStyleMaskFullSizeContentView
        )
        self.panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, w, h), style, NSBackingStoreBuffered, False
        )
        self.panel.setLevel_(NSFloatingWindowLevel)
        self.panel.setAnimationBehavior_(NSWindowAnimationBehaviorUtilityWindow)
        self.panel.setReleasedWhenClosed_(False)
        self.panel.setMovableByWindowBackground_(True)
        self.panel.setTitleVisibility_(1)  # NSWindowTitleHidden
        self.panel.setTitlebarAppearsTransparent_(True)
        # Give traffic light buttons breathing room
        self.panel.setToolbar_(None)
        self.panel.setHasShadow_(True)
        self.panel.setOpaque_(False)
        self.panel.setBackgroundColor_(NSColor.colorWithRed_green_blue_alpha_(
            1.0, 1.0, 1.0, 1.0  # Match --bg: #ffffff
        ))

        # Round corners
        self.panel.contentView().setWantsLayer_(True)
        self.panel.contentView().layer().setCornerRadius_(12)
        self.panel.contentView().layer().setMasksToBounds_(True)

        # Dismiss when clicking outside
        self.panel.setCollectionBehavior_(
            NSWindowCollectionBehaviorCanJoinAllSpaces
            | NSWindowCollectionBehaviorTransient
        )
        self.panel.setMinSize_((320, 400))

        config = WKWebViewConfiguration.alloc().init()
        content_rect = self.panel.contentView().bounds()
        self.webview = WKWebView.alloc().initWithFrame_configuration_(content_rect, config)
        self.webview.setAutoresizingMask_(0x12)
        # Transparent webview background
        self.webview.setValue_forKey_(False, "drawsBackground")
        self.panel.contentView().addSubview_(self.webview)

    def load_url(self):
        # Clear cache to pick up CSS changes
        from WebKit import WKWebsiteDataStore
        data_store = WKWebsiteDataStore.defaultDataStore()
        data_types = WKWebsiteDataStore.allWebsiteDataTypes()
        from Foundation import NSDate
        data_store.removeDataOfTypes_modifiedSince_completionHandler_(
            data_types, NSDate.distantPast(), lambda: None
        )
        url = NSURL.URLWithString_(URL)
        req = NSURLRequest.requestWithURL_(url)
        self.webview.loadRequest_(req)

    def position_below_statusitem(self, button):
        """Position the panel below the menu bar icon."""
        if not button:
            return
        # Get the status item's screen position
        button_frame = button.window().frame()
        screen = NSScreen.mainScreen().frame()

        panel_w = self.panel.frame().size.width
        panel_h = self.panel.frame().size.height

        # Center horizontally under the icon, anchor to top of panel
        x = button_frame.origin.x + (button_frame.size.width / 2) - (panel_w / 2)
        y = screen.size.height - NSStatusBar.systemStatusBar().thickness() - panel_h - 4

        # Clamp to screen edges
        if x + panel_w > screen.size.width - 10:
            x = screen.size.width - panel_w - 10
        if x < 10:
            x = 10

        self.panel.setFrameOrigin_((x, y))

    def toggle(self, button=None):
        if not self.panel:
            self.create()
            self.load_url()

        if self.panel.isVisible():
            self.panel.orderOut_(None)
        else:
            if button:
                self.position_below_statusitem(button)
            self.load_url()
            self.panel.makeKeyAndOrderFront_(None)
            NSApp.activateIgnoringOtherApps_(True)

    def is_visible(self):
        return self.panel and self.panel.isVisible()

    def reload(self):
        if self.webview:
            self.load_url()


class EmailAgentApp(rumps.App):
    def __init__(self):
        super().__init__(
            name="Email Agent",
            title=None,
            icon=None,
            menu=["Restart Server", rumps.separator],
        )
        self.server_process = None
        self.popup = PopupPanel()
        self._start_server()
        # Use a larger emoji as the title with bigger font
        self._set_icon_title()

    def _set_icon_title(self):
        """Set the menu bar title to a larger envelope emoji."""
        # Use title with a slightly larger font via attributed string
        attrs = NSDictionary.dictionaryWithObject_forKey_(
            NSFont.systemFontOfSize_(18.0), NSFontAttributeName
        )
        attr_str = NSAttributedString.alloc().initWithString_attributes_("✉", attrs)
        # We need to access the underlying status item after rumps sets up
        # For now set a simple title; we'll enhance after run starts
        self.title = "✉️"

    @rumps.clicked("Restart Server")
    def restart_server(self, _):
        self._stop_server()
        time.sleep(0.5)
        self._start_server()
        rumps.notification("Email Agent", "", "Server restarted.")
        if self.popup.is_visible():
            self._wait_for_server()
            self.popup.reload()

    def _start_server(self):
        if self.server_process and self.server_process.poll() is None:
            return
        self.server_process = subprocess.Popen(
            [sys.executable, os.path.join(_here, "web_agent.py")],
            cwd=_here,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def _stop_server(self):
        if self.server_process and self.server_process.poll() is None:
            self.server_process.terminate()
            try:
                self.server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server_process.kill()

    def _wait_for_server(self, timeout=10):
        import urllib.request
        start = time.time()
        while time.time() - start < timeout:
            try:
                urllib.request.urlopen(URL, timeout=1)
                return True
            except Exception:
                time.sleep(0.3)
        return False

    def quit(self, _=None):
        self._stop_server()
        rumps.quit_application()


def _patch_click(app):
    """Patch the status bar button to toggle the popup on click."""
    status_item = app._status_bar_item if hasattr(app, '_status_bar_item') else None
    if not status_item:
        # rumps stores it internally
        try:
            status_item = app._nsapp.nsstatusitem
        except Exception:
            pass

    # Try to set a larger font on the button
    try:
        button = status_item.button()
        font = NSFont.systemFontOfSize_(18.0)
        button.setFont_(font)
        button.setTitle_("✉️")
    except Exception:
        pass


if __name__ == "__main__":
    app = EmailAgentApp()

    def setup():
        app._wait_for_server()
        # After a brief delay, set up the click-to-toggle and enlarge icon
        time.sleep(0.5)
        try:
            _patch_click(app)
        except Exception:
            pass

    threading.Thread(target=setup, daemon=True).start()

    # Override the default click behavior: clicking the icon toggles the popup
    # rumps doesn't expose direct click handling, so we use a menu item approach
    # The user clicks the icon -> menu appears -> they can click items
    # But for a true popup toggle, we add it as the first menu action
    app.menu.insert_before("Restart Server", rumps.MenuItem("Open Chat",
        callback=lambda _: (
            app._wait_for_server() if app.server_process and app.server_process.poll() is not None else None,
            app.popup.toggle()
        )
    ))

    app.run()
