// Copyright © 2022 PsiQuantum Corp.  All rights reserved. CONFIDENTIAL

function _with_wafer_outline(element, image_width, image_height, radius) {
  const wafer_open = Array.from({length: 200}, (_, i) => {
    const rotation = -Math.PI;
    const step = (2 * Math.PI) / 200;

    return [
      rotation + step * i, // angle (in radians)
      radius,
    ];
  });

  const notch_tip = wafer_open.slice(0, 1);
  notch_tip[0][1] = radius * 0.95;

  const wafer_closed = wafer_open.concat(notch_tip);
  d3.select(element)
    .attr('viewBox', `0 0 ${image_width} ${image_height}`)
    .append('g')
    .attr('id', 'wafer_outline')
    .append('path')
    .attr('d', () => d3.lineRadial()(wafer_closed))
    .attr('transform', `translate(${image_width / 2}, ${image_height / 2})`)
    .attr('fill', 'none')
    .attr('stroke', 'black');

  return d3.select(element)
    .attr('viewBox', `0 0 ${image_width} ${image_height}`);
}


function _add_die_groups(svg, die_offset, die_size, image_width, image_height) {
  function get_transform(die) {
    const x_offset = image_width / 2 + (die.x + die_offset.x) * die_size.x;
    const y_offset = image_height / 2 - (die.y + die_offset.y + 1) * die_size.y;

    return `translate(${x_offset}, ${y_offset})`
  }

  return svg.append('g')
    .attr('transform', (d) => get_transform(d))
    .classed('unselected', true)
    .style('pointer-events', 'visible');
}

function _add_borders(groups, die_size) {
  groups.append('rect')
    .attr('width', die_size.x)
    .attr('height', die_size.y)
    .attr('stroke', 'black');
}

function _add_text(groups, die_size) {
  const x_midpoint = die_size.x / 2;
  const y_midpoint = die_size.y / 2;

  const text = groups.append('text')
    .attr('x', x_midpoint)
    .attr('y', y_midpoint)
    .attr('fill', 'black');

  text.append('tspan')
    .attr('dy', '-5px')
    .attr('x', x_midpoint)
    .text((d) => d.mes_id);
  text.append('tspan')
    .attr('dy', '12px')
    .attr('x', x_midpoint)
    .text((d) => `(${d.x},${d.y})`);
}

function _update_selection(groups) {
  return groups
    .classed('selected', (d) => d.selected)
    .classed('unselected', (d) => !d.selected);
}

function create_wafer_map(element, die_size, die_offset, dies) {
  const diameter = 300;
  const buffer = 2;
  const radius = diameter / 2;
  const image_height = diameter * buffer;
  const image_width = diameter * buffer;

  let clickable = true;

  const svg = _with_wafer_outline(element, image_width, image_height, radius);

  dies.forEach((die) => {
    die.selected = false;
  });

  let map_wireframe = svg
    .append('g')
    .attr('id', 'map_wireframe')
    .selectAll('g');

  function update(die_data) {
    map_wireframe = map_wireframe.data(die_data, (d) => `${d.x}_${d.y}`).join(
      (enter) => {
        const groups = _add_die_groups(enter, die_offset, die_size, image_width, image_height);

        groups.on('click', on_die_click)
        _add_borders(groups, die_size);
        _add_text(groups, die_size);

        return groups;
      },
      (updates) => _update_selection(updates),
    );

    element.dispatchEvent(new CustomEvent('wafer_selection_changed', {
      detail: get_die_pattern(only_selected = true),
    }));
  }

  function on_die_click(_, die) {
    if (clickable) {
      die.selected = !die.selected;
      update(dies);
    }
  }

  function get_die_pattern(only_selected = true) {
    if (only_selected) {
      return dies.filter((d) => d.selected);
    }

    return dies;
  }

  svg.node().get_die_pattern = get_die_pattern;

  svg.node().set_die_pattern = (pattern) => {
    dies.forEach((current_die) => {
      const die_data = pattern.find((d) => d.x === current_die.x && d.y === current_die.y);

      current_die.selected = die_data ? die_data.selected : false;
    });
    update(dies);
  };

  svg.node().set_clickable = (new_clickable) => {
    clickable = new_clickable;
  };

  update(dies);
}
