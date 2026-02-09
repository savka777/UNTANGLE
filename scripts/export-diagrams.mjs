#!/usr/bin/env node
/**
 * Export Excalidraw diagrams to PNG using node-canvas and roughjs
 * Renders elements directly without browser automation
 */
import { createCanvas } from 'canvas';
import rough from 'roughjs';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DIAGRAMS_DIR = path.join(__dirname, '..', 'docs', 'diagrams');
const OUTPUT_DIR = path.join(__dirname, '..', 'docs', 'assets');

// Color mapping
const COLORS = {
  '#1e1e1e': '#1e1e1e',
  '#1971c2': '#1971c2',
  '#2f9e44': '#2f9e44',
  '#9c36b5': '#9c36b5',
  '#e8590c': '#e8590c',
  '#c92a2a': '#c92a2a',
  '#868e96': '#868e96',
};

function getBounds(elements) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;

  for (const el of elements) {
    if (el.isDeleted) continue;
    const x = el.x || 0;
    const y = el.y || 0;
    const w = el.width || 100;
    const h = el.height || 50;

    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + w);
    maxY = Math.max(maxY, y + h);

    // Account for arrow points
    if (el.points) {
      for (const [px, py] of el.points) {
        minX = Math.min(minX, x + px);
        minY = Math.min(minY, y + py);
        maxX = Math.max(maxX, x + px);
        maxY = Math.max(maxY, y + py);
      }
    }
  }

  return { minX, minY, maxX, maxY, width: maxX - minX, height: maxY - minY };
}

function renderElement(ctx, rc, el, offsetX, offsetY) {
  if (el.isDeleted) return;

  const x = (el.x || 0) - offsetX;
  const y = (el.y || 0) - offsetY;
  const w = el.width || 100;
  const h = el.height || 50;

  const options = {
    stroke: el.strokeColor || '#1e1e1e',
    fill: el.backgroundColor !== 'transparent' ? el.backgroundColor : undefined,
    fillStyle: el.fillStyle === 'solid' ? 'solid' : 'hachure',
    strokeWidth: el.strokeWidth || 1,
    roughness: el.roughness ?? 1,
  };

  switch (el.type) {
    case 'rectangle':
      if (el.roundness) {
        // Rounded rectangle
        const radius = 8;
        ctx.beginPath();
        ctx.moveTo(x + radius, y);
        ctx.lineTo(x + w - radius, y);
        ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
        ctx.lineTo(x + w, y + h - radius);
        ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
        ctx.lineTo(x + radius, y + h);
        ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
        ctx.lineTo(x, y + radius);
        ctx.quadraticCurveTo(x, y, x + radius, y);
        ctx.closePath();

        if (options.fill) {
          ctx.fillStyle = options.fill;
          ctx.fill();
        }
        ctx.strokeStyle = options.stroke;
        ctx.lineWidth = options.strokeWidth;
        ctx.stroke();
      } else {
        rc.rectangle(x, y, w, h, options);
      }
      break;

    case 'ellipse':
      rc.ellipse(x + w / 2, y + h / 2, w, h, options);
      break;

    case 'diamond':
      const cx = x + w / 2;
      const cy = y + h / 2;
      rc.polygon([
        [cx, y],
        [x + w, cy],
        [cx, y + h],
        [x, cy]
      ], options);
      break;

    case 'arrow':
    case 'line':
      if (el.points && el.points.length >= 2) {
        const pts = el.points.map(([px, py]) => [x + px, y + py]);

        // Draw line segments
        for (let i = 0; i < pts.length - 1; i++) {
          rc.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], {
            stroke: options.stroke,
            strokeWidth: options.strokeWidth,
            roughness: options.roughness,
          });
        }

        // Draw arrowhead if arrow type
        if (el.type === 'arrow' && el.endArrowhead === 'arrow') {
          const last = pts[pts.length - 1];
          const prev = pts[pts.length - 2];
          const angle = Math.atan2(last[1] - prev[1], last[0] - prev[0]);
          const arrowLen = 10;

          ctx.beginPath();
          ctx.moveTo(last[0], last[1]);
          ctx.lineTo(
            last[0] - arrowLen * Math.cos(angle - Math.PI / 6),
            last[1] - arrowLen * Math.sin(angle - Math.PI / 6)
          );
          ctx.moveTo(last[0], last[1]);
          ctx.lineTo(
            last[0] - arrowLen * Math.cos(angle + Math.PI / 6),
            last[1] - arrowLen * Math.sin(angle + Math.PI / 6)
          );
          ctx.strokeStyle = options.stroke;
          ctx.lineWidth = options.strokeWidth;
          ctx.stroke();
        }

        // Start arrowhead
        if (el.startArrowhead === 'arrow' && pts.length >= 2) {
          const first = pts[0];
          const next = pts[1];
          const angle = Math.atan2(first[1] - next[1], first[0] - next[0]);
          const arrowLen = 10;

          ctx.beginPath();
          ctx.moveTo(first[0], first[1]);
          ctx.lineTo(
            first[0] - arrowLen * Math.cos(angle - Math.PI / 6),
            first[1] - arrowLen * Math.sin(angle - Math.PI / 6)
          );
          ctx.moveTo(first[0], first[1]);
          ctx.lineTo(
            first[0] - arrowLen * Math.cos(angle + Math.PI / 6),
            first[1] - arrowLen * Math.sin(angle + Math.PI / 6)
          );
          ctx.strokeStyle = options.stroke;
          ctx.lineWidth = options.strokeWidth;
          ctx.stroke();
        }
      }
      break;

    case 'text':
      const fontSize = el.fontSize || 16;
      const fontFamily = el.fontFamily === 3 ? 'monospace' : 'sans-serif';
      ctx.font = `${fontSize}px ${fontFamily}`;
      ctx.fillStyle = el.strokeColor || '#1e1e1e';
      ctx.textAlign = el.textAlign || 'left';
      ctx.textBaseline = 'top';

      const lines = (el.text || '').split('\n');
      const lineHeight = fontSize * 1.2;
      lines.forEach((line, i) => {
        let tx = x;
        if (el.textAlign === 'center') tx = x + w / 2;
        else if (el.textAlign === 'right') tx = x + w;
        ctx.fillText(line, tx, y + i * lineHeight);
      });
      break;
  }
}

function exportDiagram(inputFile, outputFile) {
  const diagramName = path.basename(inputFile, '.excalidraw');
  console.log(`Processing: ${diagramName}`);

  const content = fs.readFileSync(inputFile, 'utf-8');
  const data = JSON.parse(content);
  const elements = data.elements || [];

  if (elements.length === 0) {
    console.log(`  Skipping: no elements`);
    return;
  }

  // Calculate bounds with padding
  const bounds = getBounds(elements);
  const padding = 40;
  const scale = 2; // 2x resolution

  const width = Math.ceil((bounds.width + padding * 2) * scale);
  const height = Math.ceil((bounds.height + padding * 2) * scale);

  // Create canvas
  const canvas = createCanvas(width, height);
  const ctx = canvas.getContext('2d');

  // Scale for high DPI
  ctx.scale(scale, scale);

  // Fill background
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width / scale, height / scale);

  // Create rough.js canvas
  const rc = rough.canvas(canvas);

  // Calculate offset to center content
  const offsetX = bounds.minX - padding;
  const offsetY = bounds.minY - padding;

  // Sort elements by layer (render order)
  const sorted = [...elements].sort((a, b) => {
    // Text should be rendered last (on top)
    if (a.type === 'text' && b.type !== 'text') return 1;
    if (b.type === 'text' && a.type !== 'text') return -1;
    return 0;
  });

  // Render each element
  for (const el of sorted) {
    renderElement(ctx, rc, el, offsetX, offsetY);
  }

  // Save to file
  const buffer = canvas.toBuffer('image/png');
  fs.writeFileSync(outputFile, buffer);
  console.log(`  Exported: ${path.basename(outputFile)} (${width}x${height})`);
}

function main() {
  console.log('Starting Excalidraw export...\n');

  const diagrams = [
    'system-architecture',
    'marathon-loop',
    'refactoring-agent',
    'analysis-pipeline'
  ];

  for (const name of diagrams) {
    const input = path.join(DIAGRAMS_DIR, `${name}.excalidraw`);
    const output = path.join(OUTPUT_DIR, `${name}.png`);

    if (fs.existsSync(input)) {
      try {
        exportDiagram(input, output);
      } catch (err) {
        console.error(`  Failed: ${err.message}`);
      }
    }
  }

  console.log('\nDone!');
}

main();
