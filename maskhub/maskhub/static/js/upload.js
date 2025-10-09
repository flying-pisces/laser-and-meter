upload = {}


upload.modify = function(form, progress) {
    form.onsubmit = function(e){
        e.preventDefault();
        upload.uploadNow(form, progress);
    }
}

upload.uploadNow = function(form, progress) {
    // Disable the form
    upload.disableForm(form);

    // Start building and hooking the HTTP request
	var xhr = new XMLHttpRequest();

    // Listen to upload progress
    xhr.upload.addEventListener("progress", function(e) {
        var pc = parseInt(100 * (e.loaded / e.total));
        progress.style.width = pc + "%"; }, false);

    // Catch "upload done" event
    xhr.onreadystatechange = function(e) {
        if (xhr.readyState == 4) {
            if (xhr.responseURL && xhr.responseURL != form.action) {
                window.location.href = xhr.responseURL;
            } else {
                window.location.reload();
            }
        }
    }

    //Send the proper header information along with the request
    xhr.open("POST", form.action, true);

    // Grab the data from the form
    var formData = new FormData(form);
    xhr.send(formData);

    // Prevent the default upload
    return false;
}

upload.disableForm = function(form) {
    var elements = form.elements;
    for (var i = 0, len = elements.length; i < len; ++i) {
        elements[i].readOnly = true;
    }
}
