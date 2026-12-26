//! Shared offline and authoritative map editing. Only data operations, never paths from the wire.
use crate::sim::{
    Level, Player, Range,
    maps::{MapFile, SolidData, SpawnData},
};
use bevy::prelude::*;
use serde::{Deserialize, Serialize};
use std::{
    io,
    path::{Path, PathBuf},
};
#[derive(Clone, Debug)]
pub enum UndoEntry {
    Patch(usize, SolidData),
    Detail(Vec3, usize, usize, Vec<(usize, String)>),
    Solid,
    Scenery,
    Spawn(usize, SpawnData),
}

/// Pure, testable level-editing session backed by a `#34` `MapFile`.
/// Every mutation validates against `MapFile::to_range` so saved maps are
/// guaranteed to load identically on both client and headless server.
#[derive(Debug)]
pub struct EditorSession {
    pub level: Level,
    pub path: PathBuf,
    pub file: MapFile,
    pub history: Vec<UndoEntry>,
    next_spawn: usize,
}

impl EditorSession {
    pub fn open(level: Level, path: PathBuf) -> io::Result<Self> {
        let bytes = std::fs::read(&path)?;
        let file: MapFile = serde_json::from_slice(&bytes)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        file.validate(level)?;
        Ok(Self {
            level,
            path,
            file,
            history: Vec::new(),
            next_spawn: 0,
        })
    }

    pub fn from_map_file(level: Level, path: PathBuf, file: MapFile) -> io::Result<Self> {
        file.validate(level)?;
        Ok(Self {
            level,
            path,
            file,
            history: Vec::new(),
            next_spawn: 0,
        })
    }

    pub fn place_solid(
        &mut self,
        name: &str,
        ground_pos: Vec3,
        size: Vec3,
        yaw: f32,
        color: u32,
    ) -> io::Result<Range> {
        let rot = Quat::from_rotation_y(yaw).to_array();
        let solid = SolidData {
            name: name.to_owned(),
            pos: [ground_pos.x, ground_pos.y + size.y * 0.5, ground_pos.z],
            rot,
            size: size.to_array(),
            color,
            collision_only: false,
        };
        self.file.solids.push(solid);
        match self.file.to_range(self.level) {
            Ok(range) => {
                self.history.push(UndoEntry::Solid);
                Ok(range)
            }
            Err(err) => {
                self.file.solids.pop();
                Err(err)
            }
        }
    }

    pub fn place_scenery(&mut self, name: &str, ground_pos: Vec3, yaw: f32) -> io::Result<Range> {
        let rot = Quat::from_rotation_y(yaw).to_array();
        let item = SceneryData {
            name: name.to_owned(),
            pos: ground_pos.to_array(),
            rot,
            scale: [1.0, 1.0, 1.0],
        };
        self.file.scenery.push(item);
        match self.file.to_range(self.level) {
            Ok(range) => {
                self.history.push(UndoEntry::Scenery);
                Ok(range)
            }
            Err(err) => {
                self.file.scenery.pop();
                Err(err)
            }
        }
    }

    pub fn set_spawn(&mut self, pos: Vec3, yaw: f32) -> io::Result<Range> {
        if self.file.spawns.is_empty() {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "map has no spawn slots",
            ));
        }
        let idx = self.next_spawn % self.file.spawns.len();
        let prev = self.file.spawns[idx];
        self.file.spawns[idx] = SpawnData {
            pos: [pos.x, pos.z],
            yaw,
        };
        match self.file.to_range(self.level) {
            Ok(range) => {
                if range.overlaps(Vec3::new(pos.x, pos.y + 0.05, pos.z), 1.75) {
                    self.file.spawns[idx] = prev;
                    return Err(io::Error::new(
                        io::ErrorKind::InvalidData,
                        "spawn point overlaps solid geometry",
                    ));
                }
                self.next_spawn = (idx + 1) % self.file.spawns.len();
                self.history.push(UndoEntry::Spawn(idx, prev));
                Ok(range)
            }
            Err(err) => {
                self.file.spawns[idx] = prev;
                Err(err)
            }
        }
    }

    pub fn undo(&mut self) -> io::Result<Option<Range>> {
        let Some(entry) = self.history.pop() else {
            return Ok(None);
        };
        match entry {
            UndoEntry::Detail(_, plants, details, replaced) => {
                self.file.scenery.truncate(plants);
                self.file.decorations.truncate(details);
                for (i, name) in replaced {
                    self.file.scenery[i].name = name;
                }
            }
            UndoEntry::Patch(i, old) => self.file.solids[i] = old,
            UndoEntry::Solid => {
                self.file.solids.pop();
            }
            UndoEntry::Scenery => {
                self.file.scenery.pop();
            }
            UndoEntry::Spawn(idx, prev) => {
                if let Some(slot) = self.file.spawns.get_mut(idx) {
                    *slot = prev;
                    self.next_spawn = idx;
                }
            }
        }
        self.file.to_range(self.level).map(Some)
    }

    /// Save the validated `MapFile` atomically to `dest` and return its SHA-256 revision.
    pub fn save_to(&self, dest: &Path) -> io::Result<[u8; 32]> {
        self.file.validate(self.level)?;
        let json = serde_json::to_vec_pretty(&self.file)
            .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
        let rev: [u8; 32] = <sha2::Sha256 as sha2::Digest>::digest(&json).into();
        if let Some(parent) = dest.parent()
            && !parent.as_os_str().is_empty()
        {
            std::fs::create_dir_all(parent)?;
        }
        let tmp = dest.with_extension("map.json.tmp");
        std::fs::write(&tmp, &json)?;
        std::fs::rename(&tmp, dest)?;
        Ok(rev)
    }

    pub fn summary(&self) -> String {
        format!(
            "Map: {:?}   |   Solids: {}   |   Scenery: {}   |   Spawns: {}   |   Undo: {}",
            self.level,
            self.file.solids.len(),
            self.file.scenery.len(),
            self.file.spawns.len(),
            self.history.len()
        )
    }
}

/// Scenery is keyed by (level, revision). An unstamped second preview would
/// change collision while leaving the first preview's meshes in place.
pub fn stamp(map: &mut Range, file: &MapFile) {
    use sha2::Digest;
    map.4 = Some(sha2::Sha256::digest(serde_json::to_vec(file).unwrap()).into());
}

#[derive(Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Patch {
    pub material: Option<String>,
    pub height_m: Option<f32>,
    pub plant: Option<String>,
    #[serde(default)]
    pub parts: Vec<Detail>,
}

use crate::sim::{
    Hit,
    maps::{Decoration, DecorationMaterial, SceneryData, Shape, Texture},
};

#[derive(Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
pub struct Detail {
    shape: Shape,
    offset: [f32; 3],
    size: [f32; 3],
    color: u32,
    texture: Option<Texture>,
    #[serde(default)]
    yaw_deg: f32,
}

fn detail(
    shape: Shape,
    center: Vec3,
    size: [f32; 3],
    color: u32,
    texture: Option<Texture>,
    rotation: Quat,
) -> Decoration {
    Decoration {
        shape,
        pos: center.to_array(),
        size,
        rot: rotation.to_array(),
        texture_repeats: None,
        sway: None,
        material: DecorationMaterial {
            color,
            texture,
            roughness: 0.87,
            metallic: 0.,
            opacity: None,
            emissive: None,
        },
    }
}

impl EditorSession {
    pub fn paint(&mut self, hit: Hit, edit: Patch, map: &Range) -> Result<Range, String> {
        if edit.material.is_some()
            || edit.height_m.is_some()
            || (edit.plant.is_some() && !edit.parts.is_empty())
        {
            return Err("Choose one edit at a time".into());
        }
        let mut plants = Vec::new();
        let mut details = Vec::new();
        let mut replaced = Vec::new();
        if let Some(kind) = edit.plant {
            if matches!(kind.as_str(), "leaves" | "lower_branches" | "wide_branches") {
                if hit.name != "trunk" {
                    return Err("Pin a tree trunk for more leaves".into());
                }
                let tree = map.0.get(hit.surface).ok_or("Pin a tree trunk")?;
                let base = tree.pose.translation - Vec3::Y * tree.size.y * 0.5;
                let tree = self
                    .file
                    .scenery
                    .iter()
                    .filter(|s| matches!(s.name.as_str(), "fir" | "pine" | "birch"))
                    .filter(|s| (Vec3::from_array(s.pos) - base).xz().length() < 0.8)
                    .min_by(|a, b| {
                        Vec3::from_array(a.pos)
                            .distance_squared(base)
                            .total_cmp(&Vec3::from_array(b.pos).distance_squared(base))
                    })
                    .ok_or("Select a planted tree trunk")?;
                let count = self
                    .file
                    .scenery
                    .iter()
                    .filter(|s| {
                        matches!(s.name.as_str(), "fir_boughs" | "birch_leaves")
                            && s.pos == tree.pos
                    })
                    .count();
                if count >= 3 {
                    return Err("This tree has three extra layers. Undo one first.".into());
                }
                let scale = match kind.as_str() {
                    "lower_branches" => vec3(1.48, 0.54, 1.31),
                    "wide_branches" => vec3(1.75, 0.86, 1.55),
                    _ => vec3(1.29, 0.80, 1.17),
                };
                let original = if tree.name == "pine" {
                    vec3(1.15, 1.25, 1.15)
                } else {
                    Vec3::ONE
                };
                plants.push(SceneryData {
                    name: if tree.name == "birch" {
                        "birch_leaves"
                    } else {
                        "fir_boughs"
                    }
                    .into(),
                    pos: tree.pos,
                    rot: (Quat::from_array(tree.rot)
                        * Quat::from_rotation_y(1.97 + count as f32 * 2.4))
                    .to_array(),
                    scale: (Vec3::from_array(tree.scale) * scale * original).to_array(),
                });
            } else {
                if !matches!(
                    kind.as_str(),
                    "grass" | "tall_grass" | "fern" | "ground_cover" | "shrub" | "bush" | "hedge"
                ) || hit.normal.y < 0.7
                    || !matches!(hit.name, "ground" | "lawn" | "bank" | "grass" | "terrain")
                {
                    return Err("Pin a patch of soil or lawn for planting".into());
                }
                let radius = 1.5;
                if matches!(
                    kind.as_str(),
                    "grass" | "tall_grass" | "fern" | "ground_cover"
                ) {
                    for (i, p) in self.file.scenery.iter().enumerate() {
                        if matches!(
                            p.name.as_str(),
                            "grass" | "tall_grass" | "fern" | "ground_cover"
                        ) && Vec3::from_array(p.pos).distance(hit.point) < radius
                            && p.name != kind
                        {
                            replaced.push((i, p.name.clone()));
                        }
                    }
                }
                if replaced.is_empty() {
                    let n = if matches!(kind.as_str(), "bush" | "shrub" | "hedge") {
                        1
                    } else {
                        12
                    };
                    for j in 0..n {
                        let a = (self.file.scenery.len() + j) as f32 * 2.4;
                        let pos = hit.point
                            + vec3(a.sin(), 0., a.cos()) * radius * (j as f32 / n as f32).sqrt();
                        let Some(site) = map.ray(pos + Vec3::Y * 0.6, Vec3::NEG_Y, 1.2) else {
                            continue;
                        };
                        if site.name != hit.name || site.normal.y < 0.7 {
                            continue;
                        }
                        plants.push(SceneryData {
                            name: kind.clone(),
                            pos: site.point.to_array(),
                            rot: Quat::from_rotation_y(a).to_array(),
                            scale: [1.; 3],
                        });
                    }
                }
                for &(i, _) in &replaced {
                    self.file.scenery[i].name = kind.clone();
                }
            }
        } else {
            if edit.parts.len() > 10 {
                return Err("At most 10 parts per preview".into());
            }
            for d in edit.parts {
                let offset = Vec3::from_array(d.offset);
                if offset.length() > 8. || d.size.iter().any(|v| *v > 8.) {
                    return Err("Keep details within 8 m of the pin".into());
                }
                details.push(detail(
                    d.shape,
                    hit.point + offset,
                    d.size,
                    d.color,
                    d.texture,
                    Quat::from_rotation_y(d.yaw_deg.to_radians()),
                ));
            }
        }
        if replaced.is_empty() && plants.is_empty() && details.is_empty() {
            return Err("No suitable surface".into());
        }
        self.history.push(UndoEntry::Detail(
            hit.point,
            self.file.scenery.len(),
            self.file.decorations.len(),
            replaced,
        ));
        self.file.scenery.extend(plants);
        self.file.decorations.extend(details);
        match self.file.to_range(self.level) {
            Ok(mut built) => {
                stamp(&mut built, &self.file);
                Ok(built)
            }
            Err(e) => {
                let _ = self.undo();
                Err(e.to_string())
            }
        }
    }
}

pub fn editable(s: &SolidData) -> bool {
    !s.collision_only
        && matches!(
            s.name.as_str(),
            "wall"
                | "brick"
                | "concrete"
                | "wood"
                | "metal"
                | "stone"
                | "partition"
                | "facade"
                | "stucco"
        )
}

impl EditorSession {
    pub fn patch(
        &mut self,
        i: usize,
        patch: Patch,
        player: &Player,
        current: &Range,
    ) -> Result<Range, String> {
        let old = self
            .file
            .solids
            .get(i)
            .filter(|s| editable(s))
            .ok_or("Aim at a visible wall")?
            .clone();
        let mut new = old.clone();
        if let Some(material) = patch.material {
            new.color = match material.as_str() {
                "brick" => 0x8f4a35,
                "concrete" => 0x909090,
                "wood" => 0x6a4a32,
                "metal" => 0x42484a,
                "stone" => 0x999890,
                _ => return Err("Use brick, concrete, wood, metal or stone".into()),
            };
            new.name = material;
        }
        if let Some(h) = patch.height_m {
            if !(0.25..=12.).contains(&h) || (Quat::from_array(old.rot) * Vec3::Y).y < 0.9999 {
                return Err("Use an upright wall and a height of 0.25 to 12 m".into());
            }
            new.pos[1] += (h - old.size[1]) * 0.5;
            new.size[1] = h;
        }
        if old == new {
            return Err("No change to the selected wall".into());
        }
        self.file.solids[i] = new;
        let result = self
            .file
            .to_range(self.level)
            .map_err(|e| e.to_string())
            .and_then(|mut built| {
                if patch.height_m.is_some() {
                    let blocked = |feet| matches!(built.blocker(feet, 1.75), Some(crate::sim::Blocker::Solid(j,_)) if j == i);
                    if blocked(player.feet)
                        || self.file.spawns.iter().any(|spawn| {
                            let [x, z] = spawn.pos;
                            blocked(Vec3::new(
                                x,
                                current.surface_height(x, z).unwrap_or(0.) + 0.05,
                                z,
                            ))
                        })
                    {
                        return Err("That would block the player or a spawn".into());
                    }
                }
                stamp(&mut built, &self.file);
                Ok(built)
            });
        if result.is_ok() {
            self.history.push(UndoEntry::Patch(i, old))
        } else {
            self.file.solids[i] = old
        }
        result
    }
}

/// Only the authenticated, current editor may propose an operation. The server
/// raycasts the pin again and never trusts a client-supplied solid or file.
#[derive(Serialize, Deserialize)]
pub(super) struct Request {
    pub base: [u8; 32],
    pub eye: Vec3,
    pub forward: Vec3,
    pub surface: usize,
    pub patch: Option<String>,
}

#[derive(Serialize, Deserialize)]
struct Change {
    solid: Option<(usize, SolidData)>,
    plants: usize,
    details: usize,
    rename: Vec<(usize, String)>,
    grow: Vec<SceneryData>,
    add: Vec<Decoration>,
}

impl Change {
    fn capture(file: &MapFile, entry: &UndoEntry) -> Result<Self, String> {
        let mut out = Self {
            solid: None,
            plants: file.scenery.len(),
            details: file.decorations.len(),
            rename: vec![],
            grow: vec![],
            add: vec![],
        };
        match entry {
            UndoEntry::Patch(i, _) => out.solid = Some((*i, file.solids[*i].clone())),
            UndoEntry::Detail(_, plants, details, replaced) => {
                out.plants = *plants;
                out.details = *details;
                out.rename = replaced
                    .iter()
                    .map(|(i, _)| (*i, file.scenery[*i].name.clone()))
                    .collect();
                out.grow = file.scenery[*plants..].to_vec();
                out.add = file.decorations[*details..].to_vec();
            }
            _ => return Err("Unsupported multiplayer edit".into()),
        }
        Ok(out)
    }
}

pub(super) fn preserve(before: &Range, after: &mut Range) {
    after.set_door_states(&before.door_states());
    after.set_pane_states(&before.pane_states());
    after.set_spin_states(&before.spin_states().states);
    after.2 = before.2;
}

#[cfg(feature = "client")]
pub(super) fn receive(
    file: &mut MapFile,
    level: Level,
    revision: [u8; 32],
    data: &[u8],
) -> io::Result<Range> {
    let change: Change = serde_json::from_slice(data)?;
    let bad = || io::Error::other("Map edit out of sync. Rejoin to refresh.");
    if let Some((i, solid)) = change.solid {
        *file.solids.get_mut(i).ok_or_else(bad)? = solid;
    }
    file.scenery.truncate(change.plants);
    file.decorations.truncate(change.details);
    for (i, name) in change.rename {
        file.scenery.get_mut(i).ok_or_else(bad)?.name = name;
    }
    file.scenery.extend(change.grow);
    file.decorations.extend(change.add);
    let mut world = file.to_range(level)?;
    stamp(&mut world, file);
    if world.4 != Some(revision) {
        return Err(bad());
    }
    Ok(world)
}

#[derive(Default)]
pub(super) struct Live {
    pub owner: Option<u64>,
    history: Vec<(usize, UndoEntry)>,
    last: Option<std::time::Instant>,
}
impl Live {
    pub fn toggle(&mut self, admin: bool, id: u64, command: &str) -> Result<String, String> {
        if !admin {
            return Err("Only server admins can enable map editing.".into());
        }
        match command {
            "/edit on" | "/edit" if self.owner.is_none() => {
                self.owner = Some(id);
                Ok("enabled live editing (F7). Changes last until the map reloads".into())
            }
            "/edit off" | "/edit" if self.owner == Some(id) || command == "/edit off" => {
                *self = Self::default();
                Ok("disabled live editing".into())
            }
            "/edit on" | "/edit" => Err("An admin is already editing.".into()),
            _ => Err("Use /edit on or /edit off.".into()),
        }
    }

    pub fn apply(
        &mut self,
        req: Request,
        world: &mut Range,
        revision: &mut [u8; 32],
        bytes: &mut std::sync::Arc<[u8]>,
        player: &Player,
        occupants: impl Iterator<Item = Vec3>,
    ) -> Result<Vec<u8>, String> {
        if req.base != *revision {
            return Err("Stale pin. Select again.".into());
        }
        if self
            .last
            .is_some_and(|at| at.elapsed() < std::time::Duration::from_millis(300))
        {
            return Err("Please wait a moment between edits.".into());
        }
        self.last = Some(std::time::Instant::now());
        if !req.eye.is_finite()
            || !req.forward.is_normalized()
            || req.eye.distance(player.feet) > 4.
        {
            return Err("Stand near the pin's original viewpoint.".into());
        }

        let file = serde_json::from_slice(bytes).map_err(|e| e.to_string())?;
        let mut s = EditorSession::from_map_file(world.3, PathBuf::new(), file)
            .map_err(|e| e.to_string())?;
        let undo = req.patch.is_none();
        let (mut built, entry) = if let Some(json) = req.patch {
            let hit = world
                .ray(req.eye, req.forward, 250.)
                .filter(|h| h.surface == req.surface)
                .ok_or("Surface changed. Pin again.")?;
            let patch: Patch = serde_json::from_str(&json).map_err(|e| e.to_string())?;
            let result = if patch.plant.is_some() || !patch.parts.is_empty() {
                s.paint(hit, patch, world)?
            } else {
                s.patch(hit.surface, patch, player, world)?
            };
            (result, s.history.pop().ok_or("No change")?)
        } else {
            let (surface, last) = self.history.last().ok_or("Nothing to undo")?.clone();
            if surface != req.surface
                || matches!(&last,UndoEntry::Detail(point,..) if !world.ray(req.eye,req.forward,250.).is_some_and(|h|h.point.distance(*point)<0.05))
            {
                return Err("The latest edit belongs to another pin.".into());
            }
            s.history.push(last.clone());
            (
                s.undo()
                    .map_err(|e| e.to_string())?
                    .ok_or("Nothing to undo")?,
                last,
            )
        };
        if let UndoEntry::Patch(i, _) = &entry
            && occupants.into_iter().any(
                |p| matches!(built.blocker(p,1.75),Some(crate::sim::Blocker::Solid(j,_)) if j==*i),
            )
        {
            return Err("That would block another player.".into());
        }
        let data =
            serde_json::to_vec(&Change::capture(&s.file, &entry)?).map_err(|e| e.to_string())?;
        let layout = serde_json::to_vec(&s.file).map_err(|e| e.to_string())?;
        if data.len() > 30000 || layout.len() > super::map_join::MAX_BYTES {
            return Err("Edit exceeds map transfer limit".into());
        }
        if undo {
            self.history.pop();
        } else {
            if self.history.len() >= 64 {
                self.history.remove(0);
            }
            self.history.push((req.surface, entry));
        }
        use sha2::Digest;
        *revision = sha2::Sha256::digest(&layout).into();
        *bytes = layout.into();
        built.4 = Some(*revision);
        preserve(world, &mut built);
        *world = built;
        Ok(data)
    }
}
