function enablePopovers(){
    var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'))
    var tooltipList = tooltipTriggerList.map(function (tooltipTriggerEl) {
      return new bootstrap.Tooltip(tooltipTriggerEl)
    })

    // Clear away any open tooltips when doing an HTMX load
    var tooltips = document.getElementsByClassName("tooltip");
    for (var i=0; i<tooltips.length; i++) {
        var tooltip = tooltips[i];
        tooltip.parentNode.removeChild(tooltip);
    }
}

window.addEventListener('load', enablePopovers);
document.body.addEventListener('htmx:load', enablePopovers);
