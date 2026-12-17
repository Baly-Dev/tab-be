# Brand static assets

`tab_app_icon.png` is the official app icon (same file as `tab-fe-native/assets/brand/tab_app_icon.png`).

After updating the Flutter icon, refresh the backend copy:

```bash
cp ../tab-fe-native/assets/brand/tab_app_icon.png static/brand/tab_app_icon.png
```

Served at `GET /brand/tab-app-icon.png` for Open Graph previews on shared links.

`tab_wordmark.png` is the email wordmark (ink `#25251f`, transparent background), exported from `tab_wordmark.svg`. Served at `GET /brand/tab-wordmark.png`. Transactional templates use `{{ params.logo_url }}`, which the backend fills with this URL.