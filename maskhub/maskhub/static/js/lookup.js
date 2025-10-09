function lookupComplete(target_field, obj_id) {
    $('#' + target_field).val(obj_id); 
    $('#' + target_field + '-modal').modal('hide');
    const event = new CustomEvent("lookup_set");
    document.body.dispatchEvent(event);
}
