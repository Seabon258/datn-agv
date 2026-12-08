// Ve ma ArUco DICT_4X4_50 thanh SVG (khong can OpenCV). Bang bit lay tu cv2.aruco.drawMarker (OpenCV 4.5.4):
// moi ma 4x4 bit, doc theo hang tu tren xuong, '1' = o TRANG. Vien den rong 1 o bao quanh.
export const DICT_4X4_50: readonly string[] = ['1011010100110010', '0000111110011010', '0011001100101101', '1001100101000110', '0101010010011110', '0111100111001101', '1001111000101110', '1100010011110010', '1111111011011010', '1100111101010110', '1111100110010001', '0001000110100111', '0000111010110111', '0010101000001111', '0010010010110001', '0010011000111110', '0100011001100101', '0110011000000000', '0110110001011110', '0111011010101111', '1000011010001011', '1011000000101011', '1100110011010101', '1101110110000010', '1111111001000111', '1001010001110001', '1010110011100100', '1010010101010100', '0010000100100011', '0011010001101111', '0100010000010101', '0101011110110010', '1001111011001111', '1111000011001011', '0000100010101110', '0000100100101001', '0001100001110101', '0000010011111111', '0000110111110110', '0001110001011010', '0001011100011000', '0010101000101000', '0011001010001100', '0011100010110010', '0010010011101000', '0010111011101011', '0010110100111111', '0100101101100100', '0101000000101110', '0101000000010011']

/** Luoi 6x6 (vien + 4x4): true = den. */
export function markerGrid(id: number): boolean[][] {
  const bits = DICT_4X4_50[id]
  if (bits === undefined) throw new Error('ID ArUco phai trong 0-49')
  return Array.from({ length: 6 }, (_, r) => Array.from({ length: 6 }, (_, c) =>
    r === 0 || c === 0 || r === 5 || c === 5 ? true : bits[(r - 1) * 4 + (c - 1)] === '0'))
}

/** SVG kich thuoc THAT (mm) cua phan den; viewBox theo o, them vien trang quiet mm moi phia. */
export function markerSvg(id: number, sizeMm: number, quietMm = 10): string {
  const g = markerGrid(id)
  const cell = sizeMm / 6
  const total = sizeMm + 2 * quietMm
  const rects: string[] = []
  g.forEach((row, r) => row.forEach((black, c) => {
    if (black) rects.push(`<rect x="${(quietMm + c * cell).toFixed(3)}" y="${(quietMm + r * cell).toFixed(3)}" width="${(cell + 0.02).toFixed(3)}" height="${(cell + 0.02).toFixed(3)}"/>`)
  }))
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${total}mm" height="${total}mm" viewBox="0 0 ${total} ${total}" shape-rendering="crispEdges">` +
    `<rect width="${total}" height="${total}" fill="#fff"/><g fill="#000">${rects.join('')}</g></svg>`
}
