import * as THREE from 'three';

interface BurstParticle {
  mesh: THREE.Mesh;
  vel: THREE.Vector3;
  rotVel: THREE.Vector3;
  life: number;
  maxLife: number;
}

interface DustMote {
  mesh: THREE.Mesh;
  basePos: THREE.Vector3;
  speed: number;
  phase: number;
}

export class VFXManager {
  private group = new THREE.Group();
  private particles: BurstParticle[] = [];
  private dust: DustMote[] = [];

  private gemGeo = new THREE.OctahedronGeometry(0.09, 0);
  private palette = [0x22e3ee, 0xf4258c, 0xfbd737, 0xa892ff, 0x5de8c8];

  constructor(scene: THREE.Scene) {
    scene.add(this.group);
    this.spawnAmbientDust();
  }

  private spawnAmbientDust(): void {
    const dotGeo = new THREE.SphereGeometry(0.045, 8, 8);
    for (let i = 0; i < 38; i++) {
      const mat = new THREE.MeshBasicMaterial({
        color: this.palette[i % this.palette.length],
        transparent: true,
        opacity: 0.65,
      });
      const m = new THREE.Mesh(dotGeo, mat);
      const pos = new THREE.Vector3(
        (Math.random() - 0.5) * 18,
        -2.5 + Math.random() * 8.5,
        (Math.random() - 0.5) * 16,
      );
      m.position.copy(pos);
      this.group.add(m);
      this.dust.push({
        mesh: m,
        basePos: pos,
        speed: 0.4 + Math.random() * 0.9,
        phase: Math.random() * Math.PI * 2,
      });
    }
  }

  public emitCaptureBurst(worldPos: THREE.Vector3, count = 28): void {
    for (let i = 0; i < count; i++) {
      const mat = new THREE.MeshStandardMaterial({
        color: this.palette[i % this.palette.length],
        emissive: this.palette[i % this.palette.length],
        emissiveIntensity: 0.45,
        roughness: 0.2,
        metalness: 0.1,
      });
      const m = new THREE.Mesh(this.gemGeo, mat);
      m.position.copy(worldPos).add(new THREE.Vector3(0, 0.45, 0));
      const angle = Math.random() * Math.PI * 2;
      const spd = 2.0 + Math.random() * 4.2;
      this.group.add(m);
      this.particles.push({
        mesh: m,
        vel: new THREE.Vector3(Math.cos(angle) * spd, 3.2 + Math.random() * 4.5, Math.sin(angle) * spd),
        rotVel: new THREE.Vector3((Math.random() - 0.5) * 12, (Math.random() - 0.5) * 12, (Math.random() - 0.5) * 12),
        life: 0,
        maxLife: 0.85 + Math.random() * 0.55,
      });
    }
  }

  public update(dt: number, elapsed: number): void {
    // Update ambient sparkles
    for (const d of this.dust) {
      d.mesh.position.y = d.basePos.y + Math.sin(elapsed * d.speed + d.phase) * 0.45;
      d.mesh.position.x = d.basePos.x + Math.cos(elapsed * d.speed * 0.6 + d.phase) * 0.25;
      const s = 0.75 + 0.35 * Math.sin(elapsed * 2.2 + d.phase);
      d.mesh.scale.setScalar(s);
    }

    // Update burst particles
    for (let i = this.particles.length - 1; i >= 0; i--) {
      const p = this.particles[i];
      p.life += dt;
      if (p.life >= p.maxLife) {
        this.group.remove(p.mesh);
        (p.mesh.material as THREE.Material).dispose();
        this.particles.splice(i, 1);
        continue;
      }
      p.vel.y -= 13.5 * dt;
      p.mesh.position.addScaledVector(p.vel, dt);
      if (p.mesh.position.y < 0.06 && p.vel.y < 0) {
        p.mesh.position.y = 0.06;
        p.vel.y *= -0.45;
        p.vel.x *= 0.75;
        p.vel.z *= 0.75;
      }
      p.mesh.rotation.x += p.rotVel.x * dt;
      p.mesh.rotation.y += p.rotVel.y * dt;
      p.mesh.rotation.z += p.rotVel.z * dt;
      const remain = 1.0 - p.life / p.maxLife;
      p.mesh.scale.setScalar(Math.max(0.01, remain));
    }
  }
}
