/** restCities — the skies and places of the modern and science fiction skins. */
import { css, mix } from './restSky.ts'
import { clouds, disc, fill, glow, houses, lit, noise, onArc, ridge, shape, stars, windows, type Painter } from './restStage.ts'

// --- skies ------------------------------------------------------------------------------------

export const smokySky: Painter = (stage) => {
  const { sky, u } = stage
  stars(stage, 30)
  const body = sky.sun ?? sky.moon
  if (body !== null) {
    const { x, y } = onArc(stage, body)
    glow(stage, x, y, 40 * u, '#f4efe2', sky.sun !== null ? 0.5 : 0.3)
    fill(stage, '#f1ece0', sky.sun !== null ? 0.75 : 0.95)
    disc(stage, x, y, 5.5 * u)
  }
  clouds(stage, mix(sky.top, [0, 0, 0], 0.35), 0.4, 6)
}

/** A synthetic sun in slices; at night a thin ring takes its place. */
export const stripedSun: Painter = (stage) => {
  const { ctx, sky, u } = stage
  stars(stage, 90, '#8ff3ff')
  if (sky.sun !== null) {
    const { x, y } = onArc(stage, sky.sun)
    const radius = 12 * u
    glow(stage, x, y, 46 * u, '#ff5fa2', 0.45)
    const shine = ctx.createLinearGradient(0, y - radius, 0, y + radius)
    shine.addColorStop(0, '#ffe66d')
    shine.addColorStop(1, '#ff3d8b')
    ctx.save()
    ctx.beginPath()
    for (let i = 0; i < 8; i += 1) ctx.rect(x - radius, y - radius + i * 3 * u, radius * 2, (3 - i * 0.28) * u)
    ctx.clip()
    ctx.fillStyle = shine
    disc(stage, x, y, radius)
    ctx.restore()
  }
  if (sky.moon === null) return
  const { x, y } = onArc(stage, sky.moon)
  glow(stage, x, y, 30 * u, '#22d3ee', 0.35)
  ctx.strokeStyle = '#9ff6ff'
  ctx.lineWidth = 0.5 * u
  for (const [radius, from, to] of [[7, 0, 2], [9.5, stage.time * 0.25, stage.time * 0.25 + 1.2]]) {
    ctx.beginPath()
    ctx.arc(x, y, radius * u, from * Math.PI, to * Math.PI)
    ctx.stroke()
  }
}

/** The stars stay; they only drift while the ship keeps its orbit. */
export const deepSpace: Painter = (stage) => {
  const { w, ground, u, time, sky } = stage
  glow(stage, w * 0.25, ground * 0.4, 60 * u, '#3b2f8f', 0.35)
  glow(stage, w * 0.8, ground * 0.25, 50 * u, '#1b6a9c', 0.28)
  for (let i = 0; i < 170; i += 1) {
    const depth = noise(i + 30)
    fill(stage, '#e8eefc', 0.25 + 0.75 * depth)
    disc(stage, (noise(i) * w + w - ((time * u * (0.6 + 3 * depth)) % w)) % w, noise(i + 90) * (ground + 12 * u), (0.12 + 0.24 * depth) * u)
  }
  if (sky.sun === null) return
  const { x, y } = onArc(stage, sky.sun)
  glow(stage, x, y, 50 * u, '#9fd4ff', 0.55)
  fill(stage, '#ffffff')
  disc(stage, x, y, 3.4 * u)
  const { ctx } = stage
  const flare = ctx.createLinearGradient(x - 45 * u, 0, x + 45 * u, 0)
  flare.addColorStop(0, 'rgba(159, 212, 255, 0)')
  flare.addColorStop(0.5, 'rgba(230, 244, 255, 0.9)')
  flare.addColorStop(1, 'rgba(159, 212, 255, 0)')
  ctx.fillStyle = flare
  ctx.fillRect(x - 45 * u, y - 0.25 * u, 90 * u, 0.5 * u)
}

// --- places -----------------------------------------------------------------------------------

export const hotelStreet: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  fill(stage, mix(lit(stage, '#77756f', '#1a1a1d'), sky.bottom, 0.3))
  houses(stage, 11, { width: [7, 13], height: [20, 42] })
  fill(stage, lit(stage, '#3b3a3a', '#0c0c0e'))
  houses(stage, 5, { width: [11, 19], height: [10, 26] }, (x, top, width, i) => {
    if (i % 3 === 1) {
      const middle = x + width / 2
      shape(stage, middle, top, [[-2.6, 3], [-2.6, 8], [0, 10.4], [2.6, 8], [2.6, 3]])
      for (const leg of [-2.2, 1.7]) ctx.fillRect(middle + leg * u, top - 3 * u, 0.5 * u, 3 * u)
    }
    windows(stage, x, top, width, i + 20, '#e9dcae')
  })
  // The one color in town.
  const isOn = sky.night > 0.25 && Math.sin(time * 17) > -0.93
  const x = w / 2
  fill(stage, lit(stage, '#242324', '#050506'))
  ctx.fillRect(x - 13 * u, ground - 30 * u, 26 * u, h)
  windows(stage, x - 13 * u, ground - 30 * u, 18 * u, 77, '#e9dcae')
  if (isOn) glow(stage, x + 9 * u, ground - 21 * u, 26 * u, '#e0122f', 0.45)
  ctx.font = `bold ${4.4 * u}px 'Special Elite', 'Courier New', monospace`
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.strokeStyle = isOn ? '#ff3b50' : '#5a2228'
  ctx.lineWidth = 0.35 * u
  ctx.strokeRect(x + 6 * u, ground - 33 * u, 6 * u, 25 * u)
  fill(stage, isOn ? '#ff5b6c' : '#6b2a30')
  ;[...'HOTEL'].forEach((letter, i) => ctx.fillText(letter, x + 9 * u, ground - (30.2 - i * 4.8) * u))
  ctx.textAlign = 'start'
  ctx.textBaseline = 'alphabetic'
  fill(stage, lit(stage, '#1a1a1b', '#030304'))
  ctx.fillRect(0, ground + 2 * u, w, h)
}

export const rain: Painter = (stage) => {
  const { ctx, w, h, u, time } = stage
  ctx.strokeStyle = css([225, 225, 230], 0.16 + 0.12 * stage.sky.night)
  ctx.lineWidth = Math.max(0.6, 0.14 * u)
  ctx.beginPath()
  for (let i = 0; i < 150; i += 1) {
    const length = (3 + 3 * noise(i + 3)) * u
    const y = ((noise(i) * h + time * (110 + 60 * noise(i + 5)) * u) % (h + length)) - length
    const x = noise(i + 9) * w * 1.1 - y * 0.12
    ctx.moveTo(x, y)
    ctx.lineTo(x - length * 0.12, y + length)
  }
  ctx.stroke()
}

export const towers: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  fill(stage, mix(lit(stage, '#6f8496', '#101a26'), sky.bottom, 0.35))
  houses(stage, 31, { width: [6, 11], height: [24, 52] })
  fill(stage, lit(stage, '#33424f', '#070c12'))
  houses(stage, 8, { width: [9, 15], height: [16, 46] }, (x, top, width, i) => {
    if (i % 2 === 0) {
      ctx.fillRect(x + width / 2 - 0.2 * u, top - 7 * u, 0.4 * u, 7 * u)
      const blink = Math.max(0, Math.sin(time * 2.6 + i)) ** 4
      glow(stage, x + width / 2, top - 7 * u, 5 * u, '#ff3b2f', blink)
      fill(stage, '#ff5a3c', 0.3 + 0.7 * blink)
      disc(stage, x + width / 2, top - 7 * u, 0.5 * u)
    }
    windows(stage, x, top, width, i + 50, '#cfe3f2')
  })
  fill(stage, lit(stage, '#151c24', '#020406'))
  ctx.fillRect(0, ground + 2 * u, w, h)
  // Cars on the bridge: white one way, red the other.
  for (let i = 0; i < 22; i += 1) {
    const isAway = i % 2 === 0
    const way = (noise(i) * w + time * u * (14 + 9 * noise(i + 3))) % w
    const x = isAway ? way : w - way
    const y = ground + (isAway ? 2.8 : 4) * u
    fill(stage, isAway ? '#ff5a3c' : '#fff4d8', 0.35 + 0.6 * sky.night)
    ctx.fillRect(x, y, 2.2 * u, 0.4 * u)
  }
}

export const neonGrid: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  fill(stage, lit(stage, '#0a3144', '#020c14'))
  houses(stage, 17, { width: [6, 12], height: [6, 30] }, (x, top, width, i) => {
    ctx.strokeStyle = i % 3 ? 'rgba(34, 211, 238, 0.75)' : 'rgba(255, 95, 162, 0.8)'
    ctx.lineWidth = Math.max(0.7, 0.22 * u)
    ctx.strokeRect(x, top, width, ground - top + 2 * u)
    windows(stage, x, top, width, i + 90, i % 3 ? '#7df3ff' : '#ff9cc6')
  })
  ctx.fillStyle = '#01080d'
  ctx.fillRect(0, ground, w, h)
  glow(stage, w / 2, ground, w * 0.6, sky.bottom, 0.5)
  ctx.fillStyle = '#01080d'
  ctx.fillRect(0, ground + 0.4 * u, w, h)
  ctx.strokeStyle = 'rgba(34, 211, 238, 0.42)'
  ctx.lineWidth = Math.max(0.7, 0.18 * u)
  ctx.beginPath()
  for (let i = -30; i <= 30; i += 1) {
    ctx.moveTo(w / 2 + i * 4 * u, ground)
    ctx.lineTo(w / 2 + i * 30 * u, h)
  }
  for (let i = 0; i < 12; i += 1) {
    const near = ((i + (time * 0.7) % 1) / 12) ** 2.4
    ctx.moveTo(0, ground + near * (h - ground))
    ctx.lineTo(w, ground + near * (h - ground))
  }
  ctx.stroke()
}

/** Seen from orbit: the day side of a planet, and the lights of its cities when it turns away. */
export const planet: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  const radius = Math.max(w * 0.9, 130 * u)
  const x = w / 2
  const y = ground - 8 * u + radius
  ctx.save()
  ctx.shadowColor = '#5bc0ff'
  ctx.shadowBlur = 7 * u
  fill(stage, lit(stage, '#2f7cc0', '#0a1a3c'))
  disc(stage, x, y, radius)
  ctx.restore()
  ctx.save()
  ctx.beginPath()
  ctx.arc(x, y, radius, 0, Math.PI * 2)
  ctx.clip()
  for (let i = 0; i < 16; i += 1) {
    const along = ((noise(i) * w * 1.3 + w * 1.3 - ((time * u * 2.4) % (w * 1.3))) % (w * 1.3)) - w * 0.15
    const down = y - Math.sqrt(Math.max(0, radius ** 2 - (along - x) ** 2)) + (3 + noise(i + 7) * 26) * u
    fill(stage, i % 3 ? lit(stage, '#e3f2ff', '#27406e') : lit(stage, '#4f9a63', '#10243f'), i % 3 ? 0.4 : 0.8)
    ctx.beginPath()
    ctx.ellipse(along, down, (7 + 9 * noise(i + 2)) * u, (0.8 + 1.8 * noise(i + 4)) * u, (along - x) / radius, 0, Math.PI * 2)
    ctx.fill()
    if (i % 3) continue
    for (let light = 0; light < 16; light += 1) {
      fill(stage, '#ffd58a', Math.max(0, sky.night - 0.2))
      disc(stage, along + (noise(i * 20 + light) - 0.5) * 14 * u, down + (noise(i * 30 + light) - 0.5) * 2.4 * u, 0.2 * u)
    }
  }
  const shade = ctx.createLinearGradient(0, ground - 8 * u, 0, h)
  shade.addColorStop(0, 'rgba(2, 4, 16, 0)')
  shade.addColorStop(1, 'rgba(2, 4, 16, 0.9)')
  ctx.fillStyle = shade
  ctx.fillRect(0, 0, w, h)
  ctx.restore()
}

export const suburb: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  fill(stage, mix(lit(stage, '#86bf9a', '#2b4a68'), sky.bottom, 0.3))
  ridge(stage, (x) => 10 + Math.sin(x * 0.05) * 5)
  const colors = [['#f2c879', '#7a5f5a'], ['#e88f74', '#6b4455'], ['#8cc7bd', '#3d6073'], ['#f5e3c8', '#79707a']]
  const count = Math.ceil(w / (26 * u)) + 1
  const first = w / 2 - ((count - 1) / 2) * 26 * u
  for (let i = 0; i < count; i += 1) {
    const x = first + i * 26 * u
    const tall = 11 + 4 * noise(i + 3)
    const [day, night] = colors[i % colors.length]
    fill(stage, lit(stage, '#8b3f33', '#3a2238'))
    shape(stage, x, ground, [[-11.5, tall - 0.4], [-7, tall + 8], [7, tall + 8], [11.5, tall - 0.4]])
    shape(stage, x, ground, [[4, tall + 6], [4, tall + 11], [6.5, tall + 11], [6.5, tall + 6]])
    fill(stage, lit(stage, day, night))
    shape(stage, x, ground, [[-10, -2], [-10, tall], [10, tall], [10, -2]])
    for (const at of [-5.5, 5.5]) {
      const isLit = sky.night > 0.3 + 0.5 * noise(i * 5 + at)
      if (isLit) glow(stage, x + at * u, ground - 7 * u, 8 * u, '#ffcf70', 0.45)
      fill(stage, isLit ? '#ffe2a0' : '#dff1f4')
      ctx.fillRect(x + (at - 2.2) * u, ground - 9 * u, 4.4 * u, 4.4 * u)
      fill(stage, '#ffffff', 0.8)
      ctx.fillRect(x + (at - 0.15) * u, ground - 9 * u, 0.3 * u, 4.4 * u)
    }
    fill(stage, lit(stage, '#14746f', '#123c4a'))
    ctx.fillRect(x - 1.6 * u, ground - 6.4 * u, 3.2 * u, 8 * u)
  }
  // The cat on the roof keeps watch.
  const roof = first + Math.floor(count / 2) * 26 * u
  const top = ground - (11 + 4 * noise(Math.floor(count / 2) + 3) + 8) * u
  fill(stage, '#1d1a24')
  ctx.beginPath()
  ctx.ellipse(roof - 2 * u, top - 1.5 * u, 1.5 * u, 2 * u, 0, 0, Math.PI * 2)
  ctx.fill()
  disc(stage, roof - 2 * u, top - 4.1 * u, 1.2 * u)
  for (const ear of [-2.9, -1.1]) shape(stage, roof + ear * u, top, [[-0.5, 4.6], [0, 6.1], [0.5, 4.6]])
  ctx.strokeStyle = '#1d1a24'
  ctx.lineWidth = 0.6 * u
  ctx.lineCap = 'round'
  ctx.beginPath()
  ctx.moveTo(roof - 0.8 * u, top - 0.5 * u)
  ctx.quadraticCurveTo(roof + 2 * u, top - 0.5 * u, roof + (2 + Math.sin(time * 2.2)) * u, top - 3.4 * u)
  ctx.stroke()
  fill(stage, lit(stage, '#35644f', '#122c3c'))
  ctx.fillRect(0, ground + 1.2 * u, w, h)
}
