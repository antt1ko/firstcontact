//! Small, deterministic prefabs. Only a proposed site crosses the network.
//! The server constructs the actual geometry and checks clearance again.
use super::{EditorSession, Range, SolidData};
use bevy::prelude::*;
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Deserialize, Serialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Action {
    Building,
    Chair,
    MoveChair { right_m: f32, index: Option<usize> },
}

pub struct Plan {
    pub start: usize,
    pub replace: usize,
    pub parts: Vec<SolidData>,
    pub site: Vec3,
}

fn piece(name: &str, pos: Vec3, size: Vec3, color: u32) -> SolidData {
    SolidData {
        name: name.into(),
        pos: pos.to_array(),
        size: size.to_array(),
        rot: Quat::IDENTITY.to_array(),
        color,
        collision_only: false,
    }
}

fn chair(base: Vec3) -> Vec<SolidData> {
    let mut parts = vec![
        piece(
            "chair",
            base + Vec3::Y * 0.45,
            vec3(0.52, 0.06, 0.5),
            0x675949,
        ),
        piece(
            "chair_part",
            base + vec3(0., 0.72, -0.22),
            vec3(0.5, 0.48, 0.06),
            0x675949,
        ),
    ];
    for x in [-0.2, 0.2] {
        for z in [-0.19, 0.19] {
            parts.push(piece(
                "chair_part",
                base + vec3(x, 0.21, z),
                vec3(0.06, 0.42, 0.06),
                0x584d40,
            ))
        }
    }
    parts
}

fn building(base: Vec3, eye: Vec3) -> Vec<SolidData> {
    // A 6 x 6 m guardhouse with a clear 1.6 m entry and two window openings.
    let d = eye - base;
    let yaw = (d.x.atan2(d.z) / std::f32::consts::FRAC_PI_2).round() * std::f32::consts::FRAC_PI_2;
    let rot = Quat::from_rotation_y(yaw);
    let mut parts = Vec::new();
    let mut add = |name, pos: Vec3, size, color| {
        let mut wall = piece(name, base + rot * pos, size, color);
        wall.rot = rot.to_array();
        parts.push(wall)
    };
    add("brick", vec3(0., 1.5, -2.9), vec3(6., 3., 0.2), 0x8f4a35);
    for side in [-1., 1.] {
        add(
            "brick",
            vec3(side * 1.9, 1.5, 2.9),
            vec3(2.2, 3., 0.2),
            0x8f4a35,
        );
        for z in [-1.9, 1.9] {
            add(
                "brick",
                vec3(side * 2.9, 1.5, z),
                vec3(0.2, 3., 1.8),
                0x8f4a35,
            );
        }
        for (y, h) in [(0.5, 1.), (2.65, 0.7)] {
            add("brick", vec3(side * 2.9, y, 0.), vec3(0.2, h, 2.), 0x8f4a35);
        }
        add(
            "wood",
            vec3(side * 2.9, 1.03, 0.),
            vec3(0.32, 0.06, 2.),
            0x675949,
        );
    }
    add(
        "concrete",
        vec3(0., 2.65, 2.9),
        vec3(1.6, 0.7, 0.2),
        0x909090,
    );
    add("roof", vec3(0., 3.12, 0.), vec3(6.6, 0.24, 6.6), 0x584d40);
    parts
}

impl EditorSession {
    pub fn plan(
        &self,
        world: &Range,
        eye: Vec3,
        dir: Vec3,
        action: &Action,
        site: Option<Vec3>,
    ) -> Result<Plan, String> {
        let forward = dir
            .with_y(0.)
            .try_normalize()
            .ok_or("Look toward the horizon")?;
        let right = forward.cross(Vec3::Y);
        let big = matches!(action, Action::Building);
        let mut start = self.file.solids.len();
        let mut replace = 0;
        let mut fixed = site;
        if let Action::MoveChair { right_m, index } = action {
            if !(0.01..=5.).contains(&right_m.abs()) {
                return Err("Move by 1 cm to 5 m".into());
            }
            let hit = world.ray(eye, dir, 18.).map(|h| h.surface);
            let mut candidates = self.file.solids.windows(6).enumerate().filter(|(i, g)| {
                g[0].name == "chair"
                    && g[1..].iter().all(|p| p.name == "chair_part")
                    && index.is_none_or(|id| id == *i)
                    && Vec3::from_array(g[0].pos).distance(eye) <= 18.
            });
            let (idx, g) = candidates
                .clone()
                .find(|(i, _)| hit.is_some_and(|h| (*i..*i + 6).contains(&h)))
                .or_else(|| {
                    let one = candidates.next()?;
                    candidates.next().is_none().then_some(one)
                })
                .ok_or("Aim at one nearby editable chair or specify its index")?;
            start = idx;
            replace = 6;
            fixed = Some(Vec3::from_array(g[0].pos) - Vec3::Y * 0.45 + right * *right_m);
        }
        let radius = if big { 3.8 } else { 0.32 };
        let height = if big { 3.3 } else { 1. };
        let valid = |p: Vec3| {
            if !p.is_finite() || p.distance(eye) > 19. || (eye.y - p.y - 1.5).abs() > 1.5 {
                return false;
            }
            let near = |x: f32, z: f32, r: f32| (p.x - x).abs() < r && (p.z - z).abs() < r;
            if near(eye.x, eye.z, radius + 0.5)
                || self
                    .file
                    .spawns
                    .iter()
                    .map(|s| s.pos)
                    .chain(self.file.fallback_spawns.iter().copied())
                    .any(|[x, z]| near(x, z, radius + 0.6))
            {
                return false;
            }
            if world.0.iter().enumerate().any(|(i, s)| {
                if (start..start + replace).contains(&i) {
                    return false;
                }
                let extent = Mat3::from_quat(s.pose.rotation).abs() * s.size * 0.5;
                let d = (s.pose.translation - (p + Vec3::Y * (height + 0.025) * 0.5)).abs();
                d.cmplt(extent + vec3(radius, (height - 0.025) * 0.5, radius))
                    .all()
            }) {
                return false;
            }
            if self.file.models.iter().any(|m| {
                !matches!(m.name, crate::sim::maps::Model::Grass)
                    && near(m.pos[0], m.pos[2], radius + 0.5)
            }) {
                return false;
            }
            // Don't guess clearance against arbitrary triangles.
            if world.5.collision_trimesh.is_some() {
                return false;
            }
            let r = if big { 3. } else { 0.22 };
            [-r, 0., r].into_iter().all(|x| {
                [-r, 0., r].into_iter().all(|z| {
                    world
                        .ray(p + vec3(x, 0.04, z), Vec3::NEG_Y, 0.07)
                        .is_some_and(|h| h.normal.y > 0.999 && (p.y - h.point.y).abs() < 0.015)
                })
            })
        };
        let base = if let Some(p) = fixed {
            if !valid(p) {
                return Err("Site blocked, too far away or unsupported ground".into());
            }
            p
        } else {
            let distances = if big { [8., 12., 16.] } else { [2., 3., 4.] };
            distances
                .into_iter()
                .flat_map(|d| {
                    [0., 30., -30., 60., -60., 90., -90., 135., -135., 180.]
                        .into_iter()
                        .map(move |a: f32| {
                            eye + Quat::from_rotation_y(a.to_radians()) * forward * d
                        })
                })
                .filter_map(|p| world.ray(p + Vec3::Y, Vec3::NEG_Y, 5.))
                .filter(|h| {
                    matches!(
                        h.name,
                        "ground"
                            | "lawn"
                            | "gravel"
                            | "asphalt"
                            | "platform"
                            | "concrete"
                            | "stone"
                            | "wood"
                    )
                })
                .map(|h| h.point)
                .find(|p| valid(*p))
                .ok_or("No clear flat site nearby. Try another location on a native map.")?
        };
        let parts = if big {
            building(base, eye)
        } else {
            chair(base)
        };
        Ok(Plan {
            start,
            replace,
            parts,
            site: base,
        })
    }
}
