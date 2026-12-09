package com.prashobhpaul.overlytix;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.window.OnBackInvokedDispatcher;

import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * Overlytix for Android: one screen that shows the live web app.
 *
 * The web app is the product. This shell adds what a browser tab lacks:
 *  - the logo on screen from the first frame, whatever the network is doing;
 *  - a copy of the web app packed inside the APK (assets/www), used for the first launch and
 *    whenever the site cannot be reached, so the app opens at once and works offline;
 *  - a Back button that walks the app's own screens;
 *  - links to other sites opening in the phone's browser.
 * After the first launch the site's service worker keeps its own up-to-date copy on the phone,
 * and the packed copy steps aside so the app never gets stuck on an old version.
 */
public class MainActivity extends Activity {

    private static final String HOME = "https://prashobhpaul.github.io/OverlytiX/";
    private static final String HOST = "prashobhpaul.github.io";
    private static final String PATH = "/OverlytiX/";
    private static final String OFFLINE = "file:///android_asset/offline.html";
    private static final String WWW = "www";
    private static final String PREFS = "overlytix";
    private static final String SEEDED = "seededVersion";
    private static final int NAVY = Color.rgb(1, 12, 44);

    private static final Map<String, String> MIME = new HashMap<>();
    static {
        MIME.put("html", "text/html"); MIME.put("js", "text/javascript"); MIME.put("css", "text/css");
        MIME.put("json", "application/json"); MIME.put("csv", "text/csv"); MIME.put("webp", "image/webp");
        MIME.put("png", "image/png"); MIME.put("jpg", "image/jpeg"); MIME.put("woff2", "font/woff2");
        MIME.put("svg", "image/svg+xml");
    }

    private FrameLayout root;
    private WebView web;
    private View cover;
    private final Set<String> packed = new HashSet<>();
    /** True while the packed copy answers for the site: on a first launch, or when the site cannot be reached. */
    private boolean usePacked;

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

        listPacked(WWW);
        SharedPreferences prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        usePacked = !packed.isEmpty() && prefs.getInt(SEEDED, 0) != BuildConfig.VERSION_CODE;

        addWebView();
        addCover();

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::goBack);
        }

        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) {
            web.loadUrl(HOME);
        }
    }

    /** Every file packed under assets/www, as paths relative to the site root. */
    private void listPacked(String dir) {
        try {
            String[] names = getAssets().list(dir);
            if (names == null) return;
            for (String name : names) {
                String full = dir + "/" + name;
                if (name.contains(".")) packed.add(full.substring(WWW.length() + 1));
                else listPacked(full);
            }
        } catch (IOException ignored) {
            // nothing packed: the app simply loads from the network
        }
    }

    /** The logo, on screen from the first frame until the page has painted. */
    private void addCover() {
        FrameLayout c = new FrameLayout(this);
        c.setBackgroundColor(NAVY);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.launch_logo);
        int size = Math.round(200 * getResources().getDisplayMetrics().density);
        c.addView(logo, new FrameLayout.LayoutParams(size, size, Gravity.CENTER));
        root.addView(c, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        cover = c;
    }

    private void dropCover() {
        final View c = cover;
        if (c == null) return;
        cover = null;
        c.animate().alpha(0f).setDuration(220).withEndAction(() -> root.removeView(c)).start();
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void addWebView() {
        web = new WebView(this);
        web.setBackgroundColor(NAVY);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);          // the app is a JavaScript app; only our own site is ever loaded here
        s.setDomStorageEnabled(true);          // saved season and the service worker's offline copy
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
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return usePacked ? fromPack(request) : null;
            }

            @Override
            public void onPageCommitVisible(WebView view, String url) {
                dropCover();
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                dropCover();
                // The page loaded from our site: from the next launch its own stored copy takes over.
                if (url != null && url.startsWith(HOME)) {
                    getSharedPreferences(PREFS, MODE_PRIVATE).edit().putInt(SEEDED, BuildConfig.VERSION_CODE).apply();
                }
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                // Only a failure of the page itself; missing data files are handled by the web app.
                if (!request.isForMainFrame() || !isOurs(request.getUrl())) return;
                if (!usePacked && packed.contains("index.html")) {
                    usePacked = true;              // the site is unreachable: open from the packed copy
                    view.loadUrl(HOME);
                } else {
                    view.loadUrl(OFFLINE);
                }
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

        root.addView(web, 0, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    /** Answer a request for one of the site's own files from the copy packed in the APK, if it is there. */
    private WebResourceResponse fromPack(WebResourceRequest request) {
        if (!"GET".equalsIgnoreCase(request.getMethod())) return null;
        Uri u = request.getUrl();
        if (u == null || !"https".equals(u.getScheme()) || !HOST.equalsIgnoreCase(u.getHost())) return null;
        String path = u.getPath();
        if (path == null || !path.startsWith(PATH)) return null;
        String rel = path.substring(PATH.length());
        if (rel.isEmpty()) rel = "index.html";
        if (!packed.contains(rel)) return null;                  // not packed (news, live data): the network answers
        int dot = rel.lastIndexOf('.');
        String type = MIME.get(dot < 0 ? "" : rel.substring(dot + 1).toLowerCase(Locale.ROOT));
        if (type == null) return null;
        try {
            InputStream in = getAssets().open(WWW + "/" + rel);
            boolean text = type.startsWith("text/") || type.equals("application/json");
            WebResourceResponse r = new WebResourceResponse(type, text ? "utf-8" : null, in);
            Map<String, String> headers = new HashMap<>();
            headers.put("Cache-Control", "no-cache");            // never let this copy outlive the real one in the HTTP cache
            r.setResponseHeaders(headers);
            return r;
        } catch (IOException e) {
            return null;
        }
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
    @SuppressLint("GestureBackNavigation")   // Android 13+ uses the callback registered in onCreate; this serves Android 8 to 12
    public void onBackPressed() {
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
