function jsonifyAll(evt){
    var elements = document.getElementsByClassName("inline-json");
    for (var i=0; i<elements.length; i++) {
        if (elements[i].classList.contains("inline-json-loading")) {
            var collapsed = elements[i].getAttribute("data-collapsed") != null;
            $("#"+elements[i].id).jsonViewer(JSON.parse(elements[i].textContent), {collapsed: collapsed});
            elements[i].classList.remove("inline-json-loading");
        }
    }
}

// Need to do this both for window and HTMX loads
window.addEventListener('load', jsonifyAll);
document.body.addEventListener('htmx:load', jsonifyAll);
