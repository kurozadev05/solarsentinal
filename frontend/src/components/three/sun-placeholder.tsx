"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";

/** Proves the 3D stack works. Phase 5 replaces it with real solar imagery. */
export function SunPlaceholder() {
  return (
    <Canvas camera={{ position: [0, 0, 3] }}>
      <mesh>
        <sphereGeometry args={[1, 64, 64]} />
        <meshBasicMaterial color="#f5a623" />
      </mesh>
      <OrbitControls enablePan={false} enableZoom={false} />
    </Canvas>
  );
}
