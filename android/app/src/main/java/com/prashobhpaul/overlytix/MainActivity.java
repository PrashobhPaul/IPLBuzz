package com.prashobhpaul.overlytix;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;

import java.util.Locale;

/**
 * Overlytix for Android: one screen that shows the live web app.
 *
 * The web app is the product; this shell only adds what a browser tab lacks:
 * a launcher icon, a full-screen window in the brand colour, a Back button that
 * walks the app's own screens, links to other sites opening in the phone's browser,
 * and a clear page when the phone is offline on first launch.
 */
public class MainActivity extends Activity {

    private static final String HOME = "https://prashobhpaul.github.io/OverlytiX/";
    private static final String HOST = "prashobhpaul.github.io";
    private static final String PATH = "/OverlytiX/";
    private static final String OFFLINE = "file:///android_asset/offline.html";
    private static final int NAVY = Color.rgb(1, 12, 44);

    private FrameLayout root;
    private WebView web;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        root = new FrameLayout(this);
        root.setBackgroundColor(NAVY);
        // Android 11 and later: draw edge to edge on every version (Android 15 enforces it anyway) and keep
        // the web app clear of the status bar, navigation bar, camera cut-out and keyboard ourselves.
        // The navy shows through behind the bars. Android 8 to 10 use the older built-in fitting.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(false);
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                Insets in = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout()
                        | WindowInsets.Type.ime());
                v.setPadding(in.left, in.top, in.right, in.bottom);
                return WindowInsets.CONSUMED;
            });
        } else {
            root.setFitsSystemWindows(true);
        }
        setContentView(root);
        addWebView();

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::goBack);
        }

        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) {
            web.loadUrl(HOME);
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void addWebView() {
        web = new WebView(this);
        web.setBackgroundColor(NAVY);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);          // the app is a JavaScript app; only our own site is ever loaded here
        s.setDomStorageEnabled(true);          // saved season, team and offline data
        s.setDatabaseEnabled(true);
        s.setTextZoom(100);                    // the design sets its own type sizes
        s.setSupportZoom(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setAllowFileAccess(false);           // the bundled offline page is an app asset and needs no file access
        s.setAllowContentAccess(false);
        s.setUserAgentString(s.getUserAgentString() + " OverlytixApp/" + BuildConfig.VERSION_NAME);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri u = request.getUrl();
                if (isOurs(u)) return false;                    // stay inside the app
                openOutside(u);                                 // news publishers, YouTube, mail: the phone's own apps
                return true;
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // Only a failure of the page itself. After the first visit the web app keeps its own offline copy.
                if (request.isForMainFrame() && isOurs(request.getUrl())) view.loadUrl(OFFLINE);
            }

            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                // Android reclaimed the page's memory: rebuild the view instead of crashing.
                root.removeView(web);
                web.destroy();
                addWebView();
                web.loadUrl(HOME);
                return true;
            }
        });

        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private static boolean isOurs(Uri u) {
        if (u == null) return false;
        String path = u.getPath() == null ? "" : u.getPath();
        if ("file".equals(u.getScheme())) return path.startsWith("/android_asset/");
        return "https".equals(u.getScheme()) && HOST.equalsIgnoreCase(u.getHost())
                && (path.startsWith(PATH) || path.equals(PATH.substring(0, PATH.length() - 1)));
    }

    private void openOutside(Uri u) {
        String scheme = u.getScheme() == null ? "" : u.getScheme().toLowerCase(Locale.ROOT);
        if (!scheme.equals("https") && !scheme.equals("http") && !scheme.equals("mailto") && !scheme.equals("tel")) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException ignored) {
            // no app on the phone can open it; nothing to do
        }
    }

    /** Back walks the app's own screens (match, section, Home) and leaves from Home. */
    private void goBack() {
        if (web != null && web.canGoBack() && !OFFLINE.equals(web.getUrl())) web.goBack();
        else finish();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {      // Android 12 and earlier
        goBack();
    }

    @Override
    protected void onSaveInstanceState(Bundle outState) {
        super.onSaveInstanceState(outState);
        if (web != null) web.saveState(outState);
    }

    @Override
    protected void onPause() {
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    protected void onDestroy() {
        if (web != null) {
            root.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }
}
