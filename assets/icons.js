const paths = {
  pencil: 'M3 21l1.5-6.1L16 3.4a2 2 0 0 1 2.8 0l1.8 1.8a2 2 0 0 1 0 2.8L9.1 19.5Z M13.5 6l4.5 4.5M5 15l4 4M13 21h8',
  eraser: 'm3.2 13.4 10-10a2 2 0 0 1 2.8 0l4.6 4.6a2 2 0 0 1 0 2.8L10.4 21H8l-4.8-4.8a2 2 0 0 1 0-2.8Z M7.5 9.1l7.4 7.4 M10 21h11',
  brush: 'M7.8 13.4 17.9 3.1c1.9-1.9 4.3.3 2.8 2.4L12 17 M7.8 13.4c-5.3.1-2.1 5-5.8 7 5.3 1.3 9.7.2 10-3.4Z',
  link: "M9 15l6-6 M8.5 10 6 12.5a4 4 0 0 0 5.5 5.5l2.5-2.5 M10 8.5 12.5 6a4 4 0 0 1 5.5 5.5L15.5 14",
  cube: 'M12 2 21 7v10l-9 5-9-5V7Z M3 7l9 5 9-5 M12 12v10',
  photo: 'M5 3.5h14q2 0 2 2v13q0 2-2 2H5q-2 0-2-2v-13q0-2 2-2Z M3 17l5-5 4 4 5-6 4 4 M9.5 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0Z',
  split: 'M12 2v20 M8 4.5H5q-2 0-2 2v11q0 2 2 2h3 M16 4.5h3q2 0 2 2v11q0 2-2 2h-3',
  save: 'M5 3h11l5 5v11q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Z M7 3v6h9V3 M7 21v-7h10v7',
  folder: 'M4.5 5H10l2.5 2.5H20q1.5 0 1.5 1.5v9q0 1.5-1.5 1.5H4q-1.5 0-1.5-1.5V7q0-2 2-2Z M2.5 10.5h19',
  orbit: 'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z M15 5.5c3.1-.9 5.4-.7 6.2.8 1.4 2.4-1.6 6.9-6.7 10S4 20.2 2.7 17.8C1.5 15.7 3.5 12.4 6 10 M2 10.5 6 10l.5 4',
  hand: 'M7 12V5.8a1.6 1.6 0 0 1 3.2 0V10 M10.2 6V3.8a1.6 1.6 0 0 1 3.2 0V10 M13.4 6a1.6 1.6 0 0 1 3.2 0v5 M16.6 8a1.6 1.6 0 0 1 3.2 0v6a7.5 7.5 0 0 1-13.4 4.6L3 14a1.65 1.65 0 0 1 2.5-2.1L7 13.4V12',
  rig: 'M14 4a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z M3 10l5-2 8 1 4-4 M12 8.5l-1 6.5-4 6.5 M11 15l5 1 2 5',
  grid: 'M5 3h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2V5q0-2 2-2Z M9 3v18 M15 3v18 M3 9h18 M3 15h18',
  fit: 'M3 9V5q0-2 2-2h4 M15 3h4q2 0 2 2v4 M21 15v4q0 2-2 2h-4 M9 21H5q-2 0-2-2v-4 M9 12h6 M12 9v6',
  download: 'M12 3v12 M7 10l5 5 5-5 M3.5 15v3.5q0 2 2 2h13q2 0 2-2V15',
  layers: 'M12 2.5 22 8l-10 5.5L2 8Z M2 12l10 5.5L22 12 M2 16l10 5.5L22 16',
  plus: 'M4 12h16 M12 4v16',
  lock: 'M6.5 10h11q2 0 2 2v7q0 2-2 2h-11q-2 0-2-2v-7q0-2 2-2Z M7.5 10V7a4.5 4.5 0 0 1 9 0v3 M12 14v3',
  cam: 'M4.5 7h3l2-3h5l2 3h3q2 0 2 2v9q0 2-2 2h-15q-2 0-2-2V9q0-2 2-2Z M16 13a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
  reset: 'M3.5 4.5v5h5 M3.5 9.5a8.7 8.7 0 1 1 1 7.2',
  aperture: 'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0Z M10 8.54h10.85 M14 8.54l5.42 9.39 M16 12l-5.42 9.39 M14 15.46H3.15 M10 15.46 4.58 6.07 M8 12l5.42-9.39',
  dice: 'M6 3h12q3 0 3 3v12q0 3-3 3H6q-3 0-3-3V6q0-3 3-3Z M8 8h.01 M16 8h.01 M12 12h.01 M8 16h.01 M16 16h.01',
  close: 'M5 5l14 14 M19 5 5 19',
  trash: 'M3 6h18 M9 6V3h6v3 M5.5 6l1 13q.1 2 2 2h7q1.9 0 2-2l1-13 M10 10v7 M14 10v7',
  pin: 'M13 2.5 21.5 11 M14 3.5l-5.5 6-4 .5 9.5 9.5.5-4 6-5.5 M9.25 14.75 3 21',
  check: 'M3.5 12.5 9 18 20.5 6.5'
}

const ns = 'http://www.w3.org/2000/svg'
const attributes = {
  class: 'glyph', width: 24, height: 24, viewBox: '0 0 24 24',
  fill: 'none', stroke: 'currentColor', 'stroke-width': 1.7,
  'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true'
}

export function icons(root = document) {
  const targets = Array.from(root.querySelectorAll('[data-icon]'))
  if (root.matches?.('[data-icon]')) targets.unshift(root)
  for (const el of targets) {
    const name = el.dataset.icon
    if (!Object.hasOwn(paths, name)) continue
    let svg = el.querySelector(':scope > svg.glyph')
    if (!svg) {
      svg = el.ownerDocument.createElementNS(ns, 'svg')
      for (const [key, value] of Object.entries(attributes)) svg.setAttribute(key, value)
      svg.append(el.ownerDocument.createElementNS(ns, 'path'))
      el.prepend(svg)
    }
    svg.firstElementChild.setAttribute('d', paths[name])
  }
}
