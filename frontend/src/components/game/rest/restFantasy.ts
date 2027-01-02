/** restFantasy — the skies and landscapes of the fantasy, horror and cartoon skins. */
import { mix } from './restSky.ts'
import { clouds, disc, fill, fire, glow, lit, noise, onArc, ridge, shape, stars, type Painter, type Stage } from './restStage.ts'

function crescent(stage: Stage, x: number, y: number, radius: number, color: string): void {
  const { ctx } = stage
  fill(stage, color)
  ctx.beginPath()
  ctx.arc(x, y, radius, 0.35 * Math.PI, 1.65 * Math.PI)
  ctx.arc(x + radius * 0.5, y, radius * 0.9, 1.5 * Math.PI, 0.5 * Math.PI, true)
  ctx.fill()
}

// --- skies ------------------------------------------------------------------------------------

export const openSky: Painter = (stage) => {
  const { sky, u } = stage
  stars(stage, 130)
  if (sky.sun !== null) {
    const { x, y } = onArc(stage, sky.sun)
    glow(stage, x, y, 42 * u, '#ffe2a0', 0.55)
    fill(stage, '#fff3cf')
    disc(stage, x, y, 5.5 * u)
  }
  if (sky.moon !== null) {
    const { x, y } = onArc(stage, sky.moon)
    glow(stage, x, y, 26 * u, '#bcd0ff', 0.35)
    crescent(stage, x, y, 5 * u, '#f2f4ff')
  }
  clouds(stage, mix(sky.bottom, [255, 255, 255], 0.45 * (1 - sky.night)), 0.5 - 0.3 * sky.night)
}

/** Like a woodcut: a sun with long and short rays, a moon in a ring of hours. */
export const engravedSky: Painter = (stage) => {
  const { ctx, sky, u, time } = stage
  stars(stage, 70, '#f3d89a', 0.34)
  const body = sky.sun ?? sky.moon
  if (body === null) return
  const isSun = sky.sun !== null
  const { x, y } = onArc(stage, body)
  ctx.save()
  ctx.translate(x, y)
  ctx.rotate(time * 0.12)
  ctx.strokeStyle = isSun ? 'rgba(122, 52, 24, 0.8)' : 'rgba(243, 216, 154, 0.55)'
  ctx.lineWidth = 0.35 * u
  for (let i = 0; i < 24; i += 1) {
    ctx.rotate(Math.PI / 12)
    ctx.beginPath()
    ctx.moveTo(0, 8 * u)
    ctx.lineTo(0, (isSun && i % 2 ? 14 : 10) * u)
    ctx.stroke()
  }
  ctx.beginPath()
  ctx.arc(0, 0, 7.6 * u, 0, Math.PI * 2)
  ctx.stroke()
  ctx.restore()
  if (isSun) {
    fill(stage, '#d98a35')
    disc(stage, x, y, 6.4 * u)
    return
  }
  crescent(stage, x, y, 5.6 * u, '#f3e0b0')
}

export const bloodMoonSky: Painter = (stage) => {
  const { sky, u } = stage
  stars(stage, 50, '#e8c9b0')
  if (sky.sun !== null) {
    const { x, y } = onArc(stage, sky.sun)
    glow(stage, x, y, 34 * u, '#e9c9a0', 0.4)
    fill(stage, '#e6d3b4', 0.75)
    disc(stage, x, y, 5 * u)
  }
  if (sky.moon !== null) {
    const { x, y } = onArc(stage, sky.moon)
    glow(stage, x, y, 48 * u, '#c81e1e', 0.5)
    fill(stage, '#c93a2c')
    disc(stage, x, y, 11 * u)
    fill(stage, '#8f1f1a', 0.55)
    for (const [dx, dy, r] of [[-4, -3, 2.4], [3, 2, 3.2], [-2, 5, 1.6], [5, -5, 1.4]]) disc(stage, x + dx * u, y + dy * u, r * u)
  }
  clouds(stage, '#120708', 0.45, 4)
}

/** At night the moon opens its eye and looks down. */
export const watchingSky: Painter = (stage) => {
  const { ctx, sky, u, time } = stage
  stars(stage, 40, '#cfe8a8')
  if (sky.sun !== null) {
    const { x, y } = onArc(stage, sky.sun)
    glow(stage, x, y, 40 * u, '#d8dc9a', 0.45)
  }
  if (sky.moon === null) return
  const { x, y } = onArc(stage, sky.moon)
  const open = Math.max(0, Math.sin(Math.PI * sky.moon)) ** 0.6 * (Math.sin(time * 1.9) > 0.985 ? 0.1 : 1)
  glow(stage, x, y, 44 * u, '#a3e635', 0.32)
  fill(stage, '#dbe8b4')
  disc(stage, x, y, 9 * u)
  ctx.save()
  ctx.beginPath()
  ctx.ellipse(x, y, 8 * u, 5.4 * u * open, 0, 0, Math.PI * 2)
  ctx.clip()
  fill(stage, '#7fa82a')
  disc(stage, x, y, 9 * u)
  fill(stage, '#0a1206')
  ctx.beginPath()
  ctx.ellipse(x + Math.sin(time * 0.9) * 2 * u, y + 0.6 * u, 1.2 * u, 5 * u, 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

function face(stage: Stage, x: number, y: number, isAsleep: boolean): void {
  const { ctx, u } = stage
  ctx.strokeStyle = '#111111'
  ctx.lineWidth = 0.7 * u
  ctx.lineCap = 'round'
  for (const side of [-1, 1]) {
    ctx.beginPath()
    if (isAsleep) ctx.arc(x + side * 2.8 * u, y - 0.8 * u, 1.3 * u, 0.1 * Math.PI, 0.9 * Math.PI)
    else ctx.ellipse(x + side * 2.8 * u, y - 1.4 * u, 0.35 * u, 1 * u, 0, 0, Math.PI * 2)
    ctx.stroke()
  }
  ctx.beginPath()
  if (isAsleep) ctx.arc(x, y + 3 * u, 1 * u, 0, Math.PI * 2)
  else ctx.arc(x, y + 1 * u, 3 * u, 0.15 * Math.PI, 0.85 * Math.PI)
  ctx.stroke()
}

export const cartoonSky: Painter = (stage) => {
  const { ctx, sky, w, h, u, time } = stage
  const body = sky.sun ?? sky.moon
  const isSun = sky.sun !== null
  stars(stage, 50, '#fff6b0', 0.5)
  if (body !== null) {
    const { x, y } = onArc(stage, body)
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(time * 0.15)
    fill(stage, '#ffffff', isSun ? 0.2 : 0.07)
    for (let i = 0; i < 12; i += 1) {
      ctx.rotate(Math.PI / 6)
      ctx.beginPath()
      ctx.moveTo(0, 0)
      ctx.lineTo(w + h, -(w + h) * 0.13)
      ctx.lineTo(w + h, (w + h) * 0.13)
      ctx.fill()
    }
    ctx.restore()
    fill(stage, '#111111')
    disc(stage, x, y, 9.9 * u)
    fill(stage, isSun ? '#ffd61f' : '#f4f0ff')
    disc(stage, x, y, 9 * u)
    face(stage, x, y, !isSun)
    if (!isSun) snore(stage, x + 9 * u, y - 7 * u)
  }
  clouds(stage, '#ffffff', 0.95 - 0.6 * sky.night, 4)
}

function snore(stage: Stage, x: number, y: number): void {
  const { ctx, u, time } = stage
  for (let i = 0; i < 3; i += 1) {
    const life = (time * 0.45 + i / 3) % 1
    ctx.font = `${(3 + life * 5) * u}px Bangers, Impact, sans-serif`
    ctx.lineWidth = 0.9 * u
    ctx.strokeStyle = `rgba(17, 17, 17, ${1 - life})`
    ctx.fillStyle = `rgba(253, 224, 71, ${1 - life})`
    const at: [number, number] = [x + (life * 9 + Math.sin(life * 7)) * u, y - life * 13 * u]
    ctx.strokeText('Z', ...at)
    ctx.fillText('Z', ...at)
  }
}

/** Square sun and moon, and a sky in hard steps like an old console draws it. */
export const pixelSky: Painter = (stage) => {
  const { ctx, sky, w, u, ground } = stage
  const bands = 9
  for (let i = 0; i < bands; i += 1) {
    fill(stage, mix(sky.top, sky.bottom, i / (bands - 1)))
    ctx.fillRect(0, Math.floor((i * ground) / bands), w, Math.ceil(ground / bands) + 1)
  }
  const visible = sky.night > 0.5
  for (let i = 0; visible && i < 60; i += 1) {
    if (Math.sin(stage.time * 3 + i) < -0.6) continue
    fill(stage, i % 5 ? '#ffffff' : '#ffd23f')
    ctx.fillRect(Math.floor(noise(i) * w), Math.floor(noise(i + 90) * ground), 1, 1)
  }
  const body = sky.sun ?? sky.moon
  if (body === null) return
  const { x, y } = onArc(stage, body)
  const size = Math.round(5 * u)
  const block = (color: string, dx: number, dy: number, width: number, height: number): void => {
    fill(stage, color)
    ctx.fillRect(Math.round(x + dx * size), Math.round(y + dy * size), Math.round(width * size), Math.round(height * size))
  }
  const color = sky.sun !== null ? '#ffd23f' : '#f4f4f8'
  block(color, -1, -0.6, 2, 1.2)
  block(color, -0.6, -1, 1.2, 2)
  block(sky.sun !== null ? '#fff2b0' : '#b4bcf0', -0.6, -0.6, 0.5, 0.5)
}

// --- lands ------------------------------------------------------------------------------------

function pine(stage: Stage, x: number, base: number, size: number): void {
  for (const [at, half, tall] of [[0, 2.6, 4], [2.2, 2.1, 3.8], [4.4, 1.5, 3.6]]) {
    shape(stage, x, base - at * size * stage.u, [[-half * size, 0], [0, tall * size], [half * size, 0]])
  }
}

/** Mountains, a wood, and a tent with a fire in the clearing. */
export const pineCamp: Painter = (stage) => {
  const { w, h, u, ground, ctx, sky } = stage
  const peaks = (seed: number, high: number) => (x: number) =>
    high * (0.35 + 0.65 * Math.abs(Math.sin(x * 0.045 + seed) * Math.sin(x * 0.021 + seed * 2))) + noise(Math.floor(x / 3) + seed) * 1.6
  fill(stage, mix(lit(stage, '#5f83ad', '#1b2748'), sky.bottom, 0.35))
  ridge(stage, peaks(1, 34), 3)
  fill(stage, lit(stage, '#3c6479', '#121c36'))
  ridge(stage, peaks(4, 20), 3)
  fill(stage, lit(stage, '#1f4a46', '#0a1424'))
  for (let x = 0; x < w / u + 4; x += 4) {
    if (Math.abs(x - w / u / 2) < 17) continue
    pine(stage, x * u, ground + 2 * u, 1.1 + noise(x) * 1.2)
  }
  ridge(stage, (x) => 1 + Math.sin(x * 0.07) * 0.8)
  const middle = w / 2
  fill(stage, lit(stage, '#c9783c', '#5d3524'))
  shape(stage, middle - 7 * u, ground, [[-7, -1], [0, 9], [7, -1]])
  fill(stage, lit(stage, '#5a2d18', '#1d0f0c'))
  shape(stage, middle - 7 * u, ground, [[-2.2, -1], [0, 6], [2.2, -1]])
  fire(stage, middle + 8 * u, ground + 0.6 * u, 3.2)
  fill(stage, lit(stage, '#143430', '#060d18'))
  ctx.fillRect(0, ground + u, w, h)
}

export const castle: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  const hills = (seed: number, high: number) => (x: number) => high + Math.sin(x * 0.04 + seed) * high * 0.5
  fill(stage, mix(lit(stage, '#a08a5e', '#2c2a3a'), sky.bottom, 0.4))
  ridge(stage, hills(2, 12))
  const x = w * 0.5
  const base = ground - 8 * u
  const stone = lit(stage, '#6b4a2e', '#191620')
  fill(stage, stone)
  for (const [at, half, tall] of [[-15, 2.6, 17], [-7, 3.2, 25], [2, 4.2, 20], [10, 2.8, 30], [17, 2.4, 16]]) {
    shape(stage, x, base, [[at - half, -12], [at - half, tall], [at + half, tall], [at + half, -12]])
    shape(stage, x, base, [[at - half - 0.9, tall], [at, tall + half * 2.6], [at + half + 0.9, tall]])
  }
  shape(stage, x, base, [[-16, -12], [-16, 9], [18, 9], [18, -12]])
  for (let i = -16; i < 18; i += 3) shape(stage, x, base, [[i, 9], [i, 10.6], [i + 1.6, 10.6], [i + 1.6, 9]])
  for (const [at, tall] of [[-7, 33.3], [10, 37.2]]) {
    fill(stage, '#a3311d')
    const wave = Math.sin(time * 4 + at) * 0.7
    shape(stage, x, base, [[at, tall + 4], [at + 5, tall + 3 + wave], [at, tall + 1.4]])
    fill(stage, stone)
    shape(stage, x, base, [[at - 0.2, tall], [at - 0.2, tall + 4.4], [at + 0.2, tall + 4.4], [at + 0.2, tall]])
  }
  for (const [at, up, when] of [[-15, 11, 0.3], [-7, 18, 0.5], [2, 14, 0.35], [10, 22, 0.7], [10, 15, 0.45], [-3, 3, 0.6], [6, 3, 0.4]]) {
    if (sky.night < when) continue
    fill(stage, '#f6c66a')
    ctx.fillRect(x + (at - 0.6) * u, base - (up + 2.2) * u, 1.2 * u, 2.4 * u)
  }
  fill(stage, lit(stage, '#77693c', '#17161f'))
  ridge(stage, hills(5, 6))
  fill(stage, lit(stage, '#3d3219', '#0d0c12'))
  ridge(stage, (at) => 1 + Math.sin(at * 0.05 + 1) * 1.5)
  ctx.fillRect(0, ground + 3 * u, w, h)
}

export const cathedral: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky, time } = stage
  const x = w / 2
  fill(stage, lit(stage, '#5d4b45', '#1c0c0f'))
  for (let at = -w / 2 / u - 4, i = 0; at < w / 2 / u; i += 1) {
    const wide = 5 + noise(i) * 7
    const tall = 5 + noise(i + 30) * 9
    const tip = i % 4 === 1 ? 15 : 2 + noise(i + 60) * 4
    shape(stage, x, ground, [[at, -4], [at, tall], [at + wide / 2, tall + tip], [at + wide, tall], [at + wide, -4]])
    at += wide
  }
  fill(stage, lit(stage, '#2a1d1b', '#090506'))
  for (const [at, half, tall, tip] of [[-13, 3.6, 28, 16], [13, 3.6, 28, 16], [0, 5, 20, 24]]) {
    shape(stage, x, ground, [[at - half, -4], [at - half, tall], [at, tall + tip], [at + half, tall], [at + half, -4]])
    for (const side of [-half, half]) shape(stage, x, ground, [[at + side - 0.8, tall - 1], [at + side, tall + 5], [at + side + 0.8, tall - 1]])
  }
  shape(stage, x, ground, [[-16, -4], [-16, 15], [16, 15], [16, -4]])
  const flicker = 0.75 + 0.15 * Math.sin(time * 9) + 0.1 * Math.sin(time * 23)
  fill(stage, '#e8622c', flicker * (0.3 + 0.7 * sky.night))
  disc(stage, x, ground - 18 * u, 2.6 * u)
  for (const at of [-10, -5, 0, 5, 10]) {
    ctx.beginPath()
    ctx.arc(x + at * u, ground - 8 * u, 1.1 * u, Math.PI, 0)
    ctx.rect(x + (at - 1.1) * u, ground - 8 * u, 2.2 * u, 5 * u)
    ctx.fill()
  }
  fill(stage, lit(stage, '#171010', '#040203'))
  ridge(stage, (at) => 1.5 + Math.sin(at * 0.09) * 1.2)
  for (let at = 3; at < w / u; at += 11) {
    const grave = (at + noise(at) * 5) * u
    ctx.fillRect(grave, ground - 5 * u, 2.6 * u, 6 * u)
    disc(stage, grave + 1.3 * u, ground - 5 * u, 1.3 * u)
  }
  ctx.fillRect(0, ground + 2 * u, w, h)
}

export const bats: Painter = (stage) => {
  const { ctx, w, u, ground, sky, time } = stage
  if (sky.night < 0.3) return
  for (let i = 0; i < 9; i += 1) {
    const x = ((noise(i) * w * 1.3 + time * u * (9 + 6 * noise(i + 4))) % (w * 1.3)) - w * 0.15
    const y = ground * (0.25 + 0.4 * noise(i + 8)) + Math.sin(time * 2 + i) * 4 * u
    const size = (1.2 + noise(i + 2)) * u
    const flap = Math.sin(time * 14 + i) * size
    fill(stage, '#050203', Math.min(1, sky.night * 1.4))
    ctx.beginPath()
    ctx.moveTo(x - 2.4 * size, y - flap)
    ctx.quadraticCurveTo(x - size, y - 0.3 * size, x, y)
    ctx.quadraticCurveTo(x + size, y - 0.3 * size, x + 2.4 * size, y - flap)
    ctx.quadraticCurveTo(x + size, y + size, x, y + 0.7 * size)
    ctx.quadraticCurveTo(x - size, y + size, x - 2.4 * size, y - flap)
    ctx.fill()
  }
}

function branch(stage: Stage, x: number, y: number, angle: number, length: number, seed: number): void {
  const { ctx } = stage
  const sway = Math.sin(stage.time * 0.8 + seed) * 0.02
  const endX = x + Math.cos(angle + sway) * length
  const endY = y - Math.sin(angle + sway) * length
  ctx.lineWidth = Math.max(0.5, length * 0.13)
  ctx.beginPath()
  ctx.moveTo(x, y)
  ctx.lineTo(endX, endY)
  ctx.stroke()
  if (length < 2.4 * stage.u) return
  branch(stage, endX, endY, angle + 0.3 + noise(seed) * 0.5, length * 0.7, seed + 1)
  branch(stage, endX, endY, angle - 0.25 - noise(seed + 7) * 0.55, length * 0.72, seed + 2)
}

export const deadWood: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky } = stage
  fill(stage, mix(lit(stage, '#566049', '#0e1a12'), sky.bottom, 0.4))
  ridge(stage, (x) => 8 + Math.sin(x * 0.05) * 5)
  ctx.lineCap = 'round'
  ctx.strokeStyle = `rgb(${lit(stage, '#1e261b', '#030604').map(Math.round).join(',')})`
  for (const [at, size, seed] of [[0.1, 11, 3], [0.27, 7, 9], [0.78, 9, 14], [0.94, 12, 21]]) {
    branch(stage, w * at, ground + 2 * u, Math.PI / 2, size * u, seed)
  }
  fill(stage, lit(stage, '#151c12', '#020402'))
  ridge(stage, (x) => 2 + Math.sin(x * 0.08) * 1.4)
  ctx.fillRect(0, ground + 2 * u, w, h)
}

export const fog: Painter = (stage) => {
  const { w, u, ground, time, sky } = stage
  for (let i = 0; i < 9; i += 1) {
    const x = ((noise(i) * w * 1.4 + time * u * (3 + 3 * noise(i + 5))) % (w * 1.4)) - w * 0.2
    glow(stage, x, ground - noise(i + 2) * 9 * u, (22 + 14 * noise(i + 3)) * u, mix(sky.bottom, [170, 200, 140], 0.3), 0.34)
  }
}

export const standingStones: Painter = (stage) => {
  const { ctx, w, h, u, ground, sky } = stage
  fill(stage, mix(lit(stage, '#a8714c', '#241a2b'), sky.bottom, 0.35))
  ridge(stage, (x) => 7 + 13 * Math.min(1, Math.max(0, Math.sin(x * 0.055 + 2) * 2.5)) + noise(Math.floor(x / 2)) * 0.8, 1)
  fill(stage, lit(stage, '#6e4127', '#150e18'))
  ridge(stage, (x) => 3 + Math.sin(x * 0.045) * 2)
  const x = w / 2
  fill(stage, lit(stage, '#4a3022', '#0f0a10'))
  for (const at of [-27, -15, 13, 25]) {
    const lean = noise(at + 40) - 0.5
    shape(stage, x, ground, [[at - 2, -2], [at - 1.7 + lean, 13], [at + 1.8 + lean, 14], [at + 2.2, -2]])
  }
  shape(stage, x, ground, [[-29.5, 13], [-29, 16], [-12.5, 16.6], [-12, 13.6]])
  shape(stage, x, ground, [[10.5, 13.4], [11, 16.6], [27.5, 16], [28, 13]])
  fill(stage, lit(stage, '#2f1c12', '#0a0609'))
  ridge(stage, (at) => 0.6 + Math.sin(at * 0.1) * 0.5)
  ctx.fillRect(0, ground + u, w, h)
  fire(stage, x, ground + 0.8 * u, 5.5)
}

export const cartoonHills: Painter = (stage) => {
  const { w, u, ground } = stage
  const hill = (x: number, y: number, radius: number, day: string, night: string): void => {
    fill(stage, '#111111')
    disc(stage, x, y, radius + 0.9 * u)
    fill(stage, lit(stage, day, night))
    disc(stage, x, y, radius)
  }
  hill(w * 0.14, ground + 34 * u, 46 * u, '#7ed957', '#2b5f8a')
  hill(w * 0.86, ground + 40 * u, 54 * u, '#8fe36a', '#316a96')
  const x = w * 0.5
  fill(stage, '#111111')
  shape(stage, x, ground, [[-9.9, -4], [-9.9, 8], [-12, 7.6], [0, 19.4], [12, 7.6], [9.9, 8], [9.9, -4]])
  fill(stage, '#ff7a59')
  shape(stage, x, ground, [[-9, -4], [-9, 8], [9, 8], [9, -4]])
  fill(stage, '#e02f4b')
  shape(stage, x, ground, [[-10, 8.4], [0, 18], [10, 8.4]])
  // The little house breathes in its sleep.
  fill(stage, stage.sky.night > 0.4 ? '#ffe45c' : '#ffffff')
  for (const at of [-4.6, 4.6]) disc(stage, x + at * u, ground - 4.4 * u, (2 + 0.15 * Math.sin(stage.time * 3)) * u)
  const front = Math.max(w * 0.9, 110 * u)
  hill(w * 0.5, ground + front, front, '#3f9f35', '#1b4170')
}
