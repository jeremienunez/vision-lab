import { crc32, deflateSync } from 'node:zlib';

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const WIDTH = 96;
const HEIGHT = 64;
const CLASS_COLORS = { red_box: [214, 48, 49], blue_box: [9, 98, 214] };

export const SYNTHETIC_CLASSES = Object.keys(CLASS_COLORS);

// Deterministic images holding one colored rectangle each, with the matching bounding box.
export function buildSyntheticSamples(count) {
  return Array.from({ length: count }, (_, index) => {
    const className = SYNTHETIC_CLASSES[index % SYNTHETIC_CLASSES.length];
    const box = {
      left: 6 + ((index * 7) % 40),
      top: 4 + ((index * 5) % 24),
      width: 28 + ((index * 3) % 16),
      height: 20 + ((index * 2) % 12),
    };

    return {
      filename: `synthetic-${String(index).padStart(3, '0')}.png`,
      width: WIDTH,
      height: HEIGHT,
      bytes: encodePng(paintSample({ box, color: CLASS_COLORS[className], shade: 120 + index * 4 })),
      annotation: {
        class_name: className,
        bbox: {
          x: box.left / WIDTH,
          y: box.top / HEIGHT,
          width: box.width / WIDTH,
          height: box.height / HEIGHT,
        },
        confidence: null,
      },
    };
  });
}

function paintSample({ box, color, shade }) {
  const background = Array(3).fill(Math.min(shade, 235));

  return Array.from({ length: HEIGHT }, (_, y) =>
    Array.from({ length: WIDTH }, (_unused, x) => {
      const inside =
        x >= box.left && x < box.left + box.width && y >= box.top && y < box.top + box.height;
      return inside ? color : background;
    }),
  );
}

function encodePng(rows) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(rows[0].length, 0);
  header.writeUInt32BE(rows.length, 4);
  header.set([8, 2, 0, 0, 0], 8); // 8-bit RGB, no interlacing
  const scanlines = Buffer.from(rows.flatMap((row) => [0, ...row.flat()]));

  return Buffer.concat([
    PNG_SIGNATURE,
    pngChunk('IHDR', header),
    pngChunk('IDAT', deflateSync(scanlines)),
    pngChunk('IEND', Buffer.alloc(0)),
  ]);
}

function pngChunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const length = Buffer.alloc(4);
  length.writeUInt32BE(data.length);
  const checksum = Buffer.alloc(4);
  checksum.writeUInt32BE(crc32(body));

  return Buffer.concat([length, body, checksum]);
}
