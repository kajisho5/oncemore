//! A Blu-ray tried (`run.rs` for a DVD).

use super::expect::Expect;
use super::files::{Files, Kind};
use crate::errors::Result;

pub fn bluray(_files: &Files, _kind: Kind, _e: Option<&Expect>, _go_on: super::run::GoOn) -> Result<super::run::Tried> {
    super::not_known("BDMV", "not yet")
}
