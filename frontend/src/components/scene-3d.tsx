"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";

const RED = 0x7c5cc4;
const WHITE = 0xa58ee0;

/**
 * Decorative 3D background: slowly rotating red/white wireframe solids over a perspective grid,
 * with gentle mouse parallax. "hero" is large and bright (login); "ambient" is dim (app pages).
 * Pauses when the tab is hidden, honours prefers-reduced-motion and silently does nothing without WebGL.
 */
export function Scene3D({ variant = "ambient", className = "" }: { variant?: "hero" | "ambient"; className?: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      return; // no WebGL: the page still works, just without the 3D layer
    }
    const hero = variant === "hero";
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    el.appendChild(renderer.domElement);
    renderer.domElement.style.cssText = "width:100%;height:100%;display:block";

    const scene = new THREE.Scene();
    scene.fog = new THREE.Fog(0xf7f5fc, 8, 26);
    const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 60);
    camera.position.set(0, 1.2, 9);

    const wire = (geo: THREE.BufferGeometry, color: number, opacity: number) => {
      const m = new THREE.LineSegments(new THREE.WireframeGeometry(geo), new THREE.LineBasicMaterial({ color, transparent: true, opacity }));
      return m;
    };
    const solid = (geo: THREE.BufferGeometry, color: number, opacity: number) =>
      new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color, metalness: 0.1, roughness: 0.7, emissive: color, emissiveIntensity: 0.45, transparent: true, opacity: opacity * 0.45, flatShading: true }));

    scene.add(new THREE.AmbientLight(0xffffff, 0.6));
    const key = new THREE.PointLight(RED, 60, 30);
    key.position.set(4, 4, 6);
    scene.add(key);
    const rim = new THREE.PointLight(WHITE, 30, 30);
    rim.position.set(-5, 2, 4);
    scene.add(rim);

    const group = new THREE.Group();
    scene.add(group);

    const knot = wire(new THREE.TorusKnotGeometry(1.6, 0.42, 160, 18), RED, hero ? 0.85 : 0.35);
    knot.position.set(hero ? 2.6 : 5, hero ? 0.4 : 1, hero ? -1 : -4);
    const core = solid(new THREE.IcosahedronGeometry(1.1, 0), WHITE, hero ? 0.95 : 0.25);
    core.position.set(hero ? -3 : -6, hero ? 0.6 : 0.5, hero ? -1.5 : -5);
    const ring = wire(new THREE.TorusGeometry(2.2, 0.05, 8, 64), WHITE, hero ? 0.6 : 0.25);
    ring.position.copy(core.position);
    const oct = solid(new THREE.OctahedronGeometry(0.7, 0), RED, hero ? 0.9 : 0.3);
    oct.position.set(hero ? -0.5 : 1, hero ? 2.4 : 3, hero ? -3 : -8);
    group.add(knot, core, ring, oct);

    const grid = new THREE.GridHelper(60, 60, RED, 0xd8cff2);
    grid.position.y = -2.6;
    (grid.material as THREE.Material).transparent = true;
    (grid.material as THREE.Material).opacity = hero ? 0.55 : 0.28;
    scene.add(grid);

    const pts = new Float32Array(300 * 3);
    for (let i = 0; i < pts.length; i += 3) {
      pts[i] = (Math.random() - 0.5) * 30;
      pts[i + 1] = Math.random() * 12 - 3;
      pts[i + 2] = -Math.random() * 20;
    }
    const pGeo = new THREE.BufferGeometry();
    pGeo.setAttribute("position", new THREE.BufferAttribute(pts, 3));
    const particles = new THREE.Points(pGeo, new THREE.PointsMaterial({ color: WHITE, size: 0.04, transparent: true, opacity: hero ? 0.7 : 0.35 }));
    scene.add(particles);

    const resize = () => {
      const w = el.clientWidth || 1;
      const h = el.clientHeight || 1;
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);

    const mouse = { x: 0, y: 0 };
    const onMove = (e: PointerEvent) => {
      mouse.x = (e.clientX / window.innerWidth - 0.5) * 2;
      mouse.y = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("pointermove", onMove);

    let raf = 0;
    const clock = new THREE.Clock();
    const frame = () => {
      raf = requestAnimationFrame(frame);
      const t = clock.getElapsedTime();
      knot.rotation.set(t * 0.18, t * 0.25, 0);
      core.rotation.set(t * 0.2, t * 0.3, 0);
      ring.rotation.set(t * 0.35, 0, t * 0.15);
      oct.rotation.set(t * 0.4, t * 0.3, 0);
      oct.position.y += Math.sin(t * 1.2) * 0.003;
      particles.rotation.y = t * 0.012;
      group.rotation.y += (mouse.x * 0.25 - group.rotation.y) * 0.04;
      group.rotation.x += (mouse.y * 0.12 - group.rotation.x) * 0.04;
      camera.position.x += (mouse.x * 0.8 - camera.position.x) * 0.03;
      camera.position.y += (1.2 - mouse.y * 0.5 - camera.position.y) * 0.03;
      camera.lookAt(0, 0.2, 0);
      renderer.render(scene, camera);
    };
    const start = () => {
      if (!raf && !reduced) frame();
    };
    const stop = () => {
      cancelAnimationFrame(raf);
      raf = 0;
    };
    const onVis = () => (document.hidden ? stop() : start());
    document.addEventListener("visibilitychange", onVis);
    if (reduced) renderer.render(scene, camera);
    else start();

    return () => {
      stop();
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("pointermove", onMove);
      ro.disconnect();
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose?.();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
      });
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [variant]);

  return <div ref={host} aria-hidden className={className} />;
}

/** Small spinning 3D mark (red cube with white edges) used as the brand logo. */
export function Logo3D({ size = 40 }: { size?: number }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    } catch {
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(size, size);
    el.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 20);
    camera.position.set(0, 0, 4.2);
    scene.add(new THREE.AmbientLight(0xffffff, 0.8));
    const l = new THREE.PointLight(0xffffff, 18, 20);
    l.position.set(3, 3, 4);
    scene.add(l);
    const geo = new THREE.BoxGeometry(1.5, 1.5, 1.5);
    const cube = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: RED, metalness: 0.1, roughness: 0.6, emissive: RED, emissiveIntensity: 0.35 }));
    cube.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: WHITE })));
    scene.add(cube);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    const clock = new THREE.Clock();
    const frame = () => {
      raf = requestAnimationFrame(frame);
      const t = clock.getElapsedTime();
      cube.rotation.set(0.5 + Math.sin(t * 0.6) * 0.2, t * 0.9, 0.2);
      renderer.render(scene, camera);
    };
    if (reduced) {
      cube.rotation.set(0.5, 0.7, 0.2);
      renderer.render(scene, camera);
    } else frame();
    return () => {
      cancelAnimationFrame(raf);
      geo.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [size]);
  return <div ref={host} aria-hidden style={{ width: size, height: size }} className="shrink-0" />;
}
