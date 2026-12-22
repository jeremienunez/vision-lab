import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { inflateSync } from 'node:zlib';

import { SYNTHETIC_CLASSES, buildSyntheticSamples } from '../../scripts/synthetic-dataset.mjs';

describe('synthetic smoke dataset', () => {
  it('builds distinct PNG samples with boxes inside the image', () => {
    const samples = buildSyntheticSamples(13);
    const uniqueImages = new Set(samples.map((sample) => sample.bytes.toString('base64')));

    assert.equal(uniqueImages.size, 13);
    for (const { annotation } of samples) {
      const { x, y, width, height } = annotation.bbox;
      assert.ok(SYNTHETIC_CLASSES.includes(annotation.class_name));
      assert.ok(x >= 0 && y >= 0 && width > 0 && height > 0);
      assert.ok(x + width <= 1 && y + height <= 1);
    }
  });

  it('paints the annotated rectangle', () => {
    const [{ bytes, width, height, annotation }] = buildSyntheticSamples(1);
    assert.equal(bytes.readUInt32BE(16), width);
    assert.equal(bytes.readUInt32BE(20), height);

    const dataLength = bytes.readUInt32BE(33);
    const scanlines = inflateSync(bytes.subarray(41, 41 + dataLength));
    const pixel = (x, y) => [...scanlines.subarray(y * (1 + width * 3) + 1 + x * 3).subarray(0, 3)];
    const left = annotation.bbox.x * width;
    const top = annotation.bbox.y * height;

    assert.deepEqual(pixel(left, top), [214, 48, 49]);
    assert.deepEqual(pixel(left - 1, top), [120, 120, 120]);
  });
});
