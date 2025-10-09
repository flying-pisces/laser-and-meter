document.body.addEventListener('htmx:configRequest', function(evt) {
    if (typeof api_key != "undefined") {
        evt.detail.headers["X-API-KEY"] = api_key;
    }
});
