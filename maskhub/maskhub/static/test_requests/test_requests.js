function get_selected_option(die_selection_dropdown) {
  return die_selection_dropdown.options[die_selection_dropdown.selectedIndex];
}

function is_custom(preset) {
  return preset.text === 'Custom';
}

function configure_wafer_map(wafer_map_elem) {
  if (!wafer_map_elem) {
    return;
  }

  const die_size = JSON.parse(document.getElementById('material_details-die_size').value);
  const die_offset = JSON.parse(document.getElementById('material_details-die_offset').value);
  const dies = JSON.parse(document.getElementById('material_details-dies').value);

  create_wafer_map(wafer_map_elem, die_size, die_offset, dies);
  wafer_map_elem.set_clickable(false);

  const die_selection_dropdown = document.getElementById('material_details-die_selection');

  wafer_map_elem.addEventListener('wafer_selection_changed', (e) => {
    const preset = get_selected_option(die_selection_dropdown);
    if (!is_custom(preset)) {
      return;
    }

    preset.value = JSON.stringify({key: preset.text, value: e.detail.map((die)=>({
       x: die.x,
       y: die.y,
       selected: false,
    }))});
  });

  function update_wafer_map() {
    const preset = get_selected_option(die_selection_dropdown);

    if (is_custom(preset)) {
      wafer_map_elem.set_clickable(true);
      wafer_map_elem.set_die_pattern(JSON.parse(die_selection_dropdown.value).value);
      return;
    }

    wafer_map_elem.set_clickable(false);
    wafer_map_elem.set_die_pattern(JSON.parse(die_selection_dropdown.value).value);
  }

  die_selection_dropdown.addEventListener('input', update_wafer_map);
  update_wafer_map();
}

function _set_up_wafer_map_updates(wafer_map_elem, update_estimates) {
  wafer_map_elem.addEventListener('wafer_selection_changed', (e) => {
    update_estimates(e.detail.length);
  });
  document.addEventListener('htmx:afterSettle', () => {
    update_estimates(wafer_map_elem.get_die_pattern(true).length);
  });
  update_estimates(wafer_map_elem.get_die_pattern(true).length);
}

function _set_up_count_updates(update_estimates) {
  const die_count_element = document.getElementById('test_details-die_count');

  function update() {
    update_estimates(die_count_element.value);
  }

  die_count_element.addEventListener('change', update);
  document.addEventListener('htmx:afterSettle', update);
  update()
}

function configure_time_estimates(wafer_map_elem) {
  const time_estimates_container = document.getElementById('time_estimates');
  const wafer_time_estimate_paragraph = document.createElement('p');
  const total_time_estimate_paragraph = document.createElement('p');

  time_estimates_container.appendChild(wafer_time_estimate_paragraph);
  time_estimates_container.appendChild(total_time_estimate_paragraph);

  function update_estimates(selected_dies) {
    const time_per_die_element = document.getElementById('test_details-die_test_time_m');
    const time_per_die = time_per_die_element.value;

    const dies_per_wafer = selected_dies;
    const time_per_wafer = Number((time_per_die * dies_per_wafer) / 60).toFixed(2);

    const wafer_container = document.getElementById('wafers-wafers-wrapper');
    const ignored_children = 2;
    const wafer_count = wafer_container.children.length - ignored_children;
    const total_time = Number(time_per_wafer * wafer_count).toFixed(2);

    wafer_time_estimate_paragraph.innerHTML = `Estimated Test Time per Wafer: ${time_per_wafer} hours`;
    total_time_estimate_paragraph.innerHTML = `Estimated Total Test Time: ${total_time} hours`;
  }

  if(wafer_map_elem) {
    _set_up_wafer_map_updates(wafer_map_elem, update_estimates)
  } else {
    _set_up_count_updates(update_estimates)
  }
}
