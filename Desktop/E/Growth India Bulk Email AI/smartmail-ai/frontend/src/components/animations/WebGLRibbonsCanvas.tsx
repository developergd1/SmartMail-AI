import { useEffect, useRef } from "react";

import { fitCanvasToContainer } from "@/components/animations/canvasUtils";
import { useReducedMotion } from "@/hooks/useReducedMotion";

const VERTEX_SHADER = `
  attribute vec2 aPosition;
  varying vec2 vUv;
  void main() {
    vUv = aPosition * 0.5 + 0.5;
    gl_Position = vec4(aPosition, 0.0, 1.0);
  }
`;

const FRAGMENT_SHADER = `
  precision mediump float;
  varying vec2 vUv;
  uniform float uTime;
  uniform vec2 uResolution;

  float ribbonField(vec2 uv, float freq, float speed, float offset, float thickness) {
    float wave = sin(uv.x * freq + uTime * speed + offset) * 0.16
               + cos(uv.x * (freq * 1.7) - uTime * (speed * 0.7) + offset * 1.3) * 0.07;
    float dist = abs(uv.y - (0.5 + wave));
    return smoothstep(thickness, 0.0, dist);
  }

  void main() {
    vec2 uv = vUv;
    float aspect = uResolution.x / max(uResolution.y, 1.0);
    vec2 scaledUv = vec2(uv.x * aspect * 0.65, uv.y);

    float r1 = ribbonField(scaledUv, 2.6, 0.48, 0.0, 0.16);
    float r2 = ribbonField(scaledUv, 3.4, -0.36, 1.9, 0.14);
    float r3 = ribbonField(scaledUv, 2.1, 0.30, 3.7, 0.18);
    float r4 = ribbonField(scaledUv, 4.2, 0.52, 5.1, 0.09);

    vec3 indigo = vec3(0.388, 0.400, 0.945);
    vec3 violet = vec3(0.545, 0.361, 0.965);
    vec3 cyan   = vec3(0.024, 0.714, 0.831);

    vec3 color = vec3(0.0);
    color += indigo * pow(r1, 1.6) * 0.85;
    color += violet * pow(r2, 1.8) * 0.72;
    color += cyan   * pow(r3, 2.2) * 0.45;
    color += indigo * pow(r4, 2.4) * 0.40;

    float edgeFade = smoothstep(0.0, 0.18, uv.x) * smoothstep(1.0, 0.82, uv.x)
                   * smoothstep(0.0, 0.20, uv.y) * smoothstep(1.0, 0.80, uv.y);

    gl_FragColor = vec4(color * edgeFade, 1.0);
  }
`;

function compileShader(
  gl: WebGLRenderingContext,
  type: number,
  source: string
): WebGLShader | null {
  const shader = gl.createShader(type);
  if (!shader) {
    return null;
  }
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader);
    return null;
  }
  return shader;
}

function drawCanvas2DFallback(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  timeSeconds: number
) {
  ctx.clearRect(0, 0, width, height);
  ctx.save();
  ctx.globalCompositeOperation = "lighter";

  const ribbons = [
    {
      color: "rgba(99, 102, 241, 0.26)",
      stroke: "rgba(99, 102, 241, 0.65)",
      freq: 0.0042,
      speed: 0.7,
      amp: height * 0.14,
      offset: 0,
      lineWidth: 28,
    },
    {
      color: "rgba(139, 92, 246, 0.22)",
      stroke: "rgba(139, 92, 246, 0.55)",
      freq: 0.0055,
      speed: -0.5,
      amp: height * 0.11,
      offset: 2.1,
      lineWidth: 22,
    },
    {
      color: "rgba(6, 182, 212, 0.15)",
      stroke: "rgba(6, 182, 212, 0.4)",
      freq: 0.0034,
      speed: 0.45,
      amp: height * 0.16,
      offset: 4.0,
      lineWidth: 18,
    },
  ];

  for (const ribbon of ribbons) {
    ctx.beginPath();
    for (let x = 0; x <= width; x += 12) {
      const y =
        height * 0.5 +
        Math.sin(x * ribbon.freq + timeSeconds * ribbon.speed + ribbon.offset) *
          ribbon.amp +
        Math.cos(
          x * ribbon.freq * 1.6 -
            timeSeconds * ribbon.speed * 0.6 +
            ribbon.offset
        ) *
          (ribbon.amp * 0.4);
      if (x === 0) {
        ctx.moveTo(x, y);
      } else {
        ctx.lineTo(x, y);
      }
    }

    ctx.strokeStyle = ribbon.color;
    ctx.lineWidth = ribbon.lineWidth;
    ctx.stroke();

    ctx.strokeStyle = ribbon.stroke;
    ctx.lineWidth = 1.5;
    ctx.stroke();
  }

  ctx.restore();
}

export function WebGLRibbonsCanvas() {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const reducedMotion = useReducedMotion();

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) {
      return;
    }

    let animationFrameId: number | null = null;
    let isVisible = true;
    let dimensions = fitCanvasToContainer(canvas, container);

    let gl: WebGLRenderingContext | null = null;
    try {
      gl = canvas.getContext("webgl", {
        alpha: true,
        antialias: true,
        powerPreference: "low-power",
      });
    } catch {
      gl = null;
    }

    // WebGL Shader Path
    if (gl) {
      const vert = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER);
      const frag = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER);
      const program = vert && frag ? gl.createProgram() : null;

      if (program && vert && frag) {
        gl.attachShader(program, vert);
        gl.attachShader(program, frag);
        gl.linkProgram(program);

        if (gl.getProgramParameter(program, gl.LINK_STATUS)) {
          const buffer = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
          gl.bufferData(
            gl.ARRAY_BUFFER,
            new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]),
            gl.STATIC_DRAW
          );

          const positionLoc = gl.getAttribLocation(program, "aPosition");
          const timeLoc = gl.getUniformLocation(program, "uTime");
          const resLoc = gl.getUniformLocation(program, "uResolution");

          gl.useProgram(program);
          gl.enableVertexAttribArray(positionLoc);
          gl.vertexAttribPointer(positionLoc, 2, gl.FLOAT, false, 0, 0);
          gl.enable(gl.BLEND);
          gl.blendFunc(gl.SRC_ALPHA, gl.ONE);

          const renderWebGL = (timeMs: number) => {
            if (!gl) return;
            gl.viewport(0, 0, canvas.width, canvas.height);
            gl.clearColor(0.039, 0.039, 0.039, 1.0);
            gl.clear(gl.COLOR_BUFFER_BIT);
            gl.uniform1f(timeLoc, timeMs * 0.001);
            gl.uniform2f(resLoc, canvas.width, canvas.height);
            gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
          };

          const startWebGLLoop = () => {
            if (animationFrameId !== null || reducedMotion || !isVisible) {
              return;
            }
            const tick = (now: number) => {
              if (!isVisible || reducedMotion) {
                animationFrameId = null;
                return;
              }
              renderWebGL(now);
              animationFrameId = window.requestAnimationFrame(tick);
            };
            animationFrameId = window.requestAnimationFrame(tick);
          };

          const stopLoop = () => {
            if (animationFrameId !== null) {
              window.cancelAnimationFrame(animationFrameId);
              animationFrameId = null;
            }
          };

          const resizeObserver =
            typeof ResizeObserver !== "undefined"
              ? new ResizeObserver(() => {
                  dimensions = fitCanvasToContainer(canvas, container);
                  renderWebGL(reducedMotion ? 2400 : performance.now());
                })
              : null;
          resizeObserver?.observe(container);

          const intersectionObserver =
            typeof IntersectionObserver !== "undefined"
              ? new IntersectionObserver(
                  ([entry]) => {
                    isVisible = entry.isIntersecting;
                    if (isVisible) {
                      if (reducedMotion) {
                        renderWebGL(2400);
                      } else {
                        startWebGLLoop();
                      }
                    } else {
                      stopLoop();
                    }
                  },
                  { threshold: 0.05 }
                )
              : null;
          intersectionObserver?.observe(container);

          renderWebGL(2400);
          if (!reducedMotion) {
            startWebGLLoop();
          }

          return () => {
            stopLoop();
            resizeObserver?.disconnect();
            intersectionObserver?.disconnect();
            gl?.deleteBuffer(buffer);
            gl?.deleteShader(vert);
            gl?.deleteShader(frag);
            gl?.deleteProgram(program);
          };
        }
      }
    }

    // Canvas 2D Fallback Path
    const ctx2d = canvas.getContext("2d");
    if (!ctx2d) {
      return;
    }

    const renderFallback = (timeMs: number) => {
      ctx2d.save();
      ctx2d.setTransform(dimensions.dpr, 0, 0, dimensions.dpr, 0, 0);
      drawCanvas2DFallback(
        ctx2d,
        dimensions.width,
        dimensions.height,
        timeMs * 0.001
      );
      ctx2d.restore();
    };

    const startFallbackLoop = () => {
      if (animationFrameId !== null || reducedMotion || !isVisible) {
        return;
      }
      const tick = (now: number) => {
        if (!isVisible || reducedMotion) {
          animationFrameId = null;
          return;
        }
        renderFallback(now);
        animationFrameId = window.requestAnimationFrame(tick);
      };
      animationFrameId = window.requestAnimationFrame(tick);
    };

    const stopFallbackLoop = () => {
      if (animationFrameId !== null) {
        window.cancelAnimationFrame(animationFrameId);
        animationFrameId = null;
      }
    };

    const resizeObserver =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            dimensions = fitCanvasToContainer(canvas, container);
            renderFallback(reducedMotion ? 2400 : performance.now());
          })
        : null;
    resizeObserver?.observe(container);

    const intersectionObserver =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            ([entry]) => {
              isVisible = entry.isIntersecting;
              if (isVisible) {
                if (reducedMotion) {
                  renderFallback(2400);
                } else {
                  startFallbackLoop();
                }
              } else {
                stopFallbackLoop();
              }
            },
            { threshold: 0.05 }
          )
        : null;
    intersectionObserver?.observe(container);

    renderFallback(2400);
    if (!reducedMotion) {
      startFallbackLoop();
    }

    return () => {
      stopFallbackLoop();
      resizeObserver?.disconnect();
      intersectionObserver?.disconnect();
    };
  }, [reducedMotion]);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 overflow-hidden"
    >
      <canvas ref={canvasRef} className="h-full w-full block" />
    </div>
  );
}
