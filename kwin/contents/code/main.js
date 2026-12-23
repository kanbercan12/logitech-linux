// Öne gelen pencerenin uygulama adını Logitech Kontrol servisine bildirir.
function report(window) {
    if (window && window.resourceClass)
        callDBus("org.lgk.Daemon", "/org/lgk", "org.lgk.Daemon", "WindowActivated", String(window.resourceClass));
}
workspace.windowActivated.connect(report);
