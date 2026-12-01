//! D62: Cloudflare's DNS API as the DNS security capability's [`ZoneApi`],
//! for the one zone `CLOUDFLARE_ZONE_ID` names.

use super::super::dns_security::{Caa, Ds, LiveCaa, Signing, SigningState, ZoneApi};
use super::api::{api_base, cloudflare_json, delete};
use super::query_escape;
use serde_json::{json, Value as J};

pub(super) struct Zone {
    pub token: String,
    pub zone_id: String,
}

/// Cloudflare answers a credential without the permission with error 10000
/// or HTTP 403; say which permission the call needed.
fn refused(what: &str, permission: &str, e: String) -> String {
    if e.contains("10000") || e.contains("HTTP 403") || e.contains("Authentication error") {
        return format!("{what}: {e} (the Cloudflare credential may lack the {permission} permission for this zone)");
    }
    format!("{what}: {e}")
}

fn number(v: Option<&J>) -> i64 {
    match v {
        Some(J::Number(n)) => n.as_i64().unwrap_or(0),
        Some(J::String(s)) => s.trim().parse().unwrap_or(0),
        _ => 0,
    }
}

fn decode_caa(record: &J) -> Option<LiveCaa> {
    let id = record.get("id")?.as_str()?.to_string();
    let data = record.get("data")?;
    let flags = u8::try_from(number(data.get("flags"))).ok()?;
    Some(LiveCaa {
        id,
        caa: Caa {
            flags,
            tag: data.get("tag")?.as_str()?.to_ascii_lowercase(),
            value: data.get("value")?.as_str()?.trim().to_string(),
        },
    })
}

impl Zone {
    fn zone_url(&self) -> String {
        format!("{}/zones/{}", api_base(), self.zone_id)
    }
}

impl ZoneApi for Zone {
    fn zone_name(&mut self) -> Result<String, String> {
        let zone = cloudflare_json(&self.token, "GET", &self.zone_url(), None)
            .map_err(|e| refused("read the Cloudflare zone", "Zone Read", e))?
            .unwrap_or_default();
        zone.get("name")
            .and_then(J::as_str)
            .map(str::to_string)
            .ok_or_else(|| "read the Cloudflare zone: the response has no name".into())
    }

    fn list_caa(&mut self, name: &str) -> Result<Vec<LiveCaa>, String> {
        let url = format!(
            "{}/dns_records?type=CAA&per_page=100&name={}",
            self.zone_url(),
            query_escape(name)
        );
        let result = cloudflare_json(&self.token, "GET", &url, None)
            .map_err(|e| refused("list CAA records", "DNS Read", e))?;
        let records = result
            .as_ref()
            .and_then(J::as_array)
            .cloned()
            .unwrap_or_default();
        records
            .iter()
            .filter(|r| {
                r.get("type").and_then(J::as_str) == Some("CAA")
                    && r.get("name")
                        .and_then(J::as_str)
                        .is_some_and(|n| n.trim_end_matches('.').eq_ignore_ascii_case(name))
            })
            .map(|r| {
                decode_caa(r)
                    .ok_or_else(|| "list CAA records: a record has no CAA data".to_string())
            })
            .collect()
    }

    fn create_caa(&mut self, name: &str, caa: &Caa) -> Result<(), String> {
        let mut body = String::new();
        crate::gojson::encode(
            &json!({"type": "CAA", "name": name, "ttl": 1,
                    "data": {"flags": caa.flags, "tag": caa.tag, "value": caa.value}}),
            &mut body,
        );
        cloudflare_json(
            &self.token,
            "POST",
            &format!("{}/dns_records", self.zone_url()),
            Some(body),
        )
        .map_err(|e| {
            refused(
                &format!("create CAA record {} {}", caa.tag, caa.value),
                "DNS Edit",
                e,
            )
        })?;
        Ok(())
    }

    fn delete_caa(&mut self, record: &LiveCaa) -> Result<(), String> {
        delete(
            &self.token,
            &format!("{}/dns_records/{}", self.zone_url(), record.id),
        )
        .map_err(|e| {
            refused(
                &format!("delete CAA record {} {}", record.caa.tag, record.caa.value),
                "DNS Edit",
                e,
            )
        })
    }

    fn signing(&mut self) -> Result<SigningState, String> {
        let result = cloudflare_json(
            &self.token,
            "GET",
            &format!("{}/dnssec", self.zone_url()),
            None,
        )
        .map_err(|e| refused("read DNSSEC", "DNS Read", e))?
        .unwrap_or_default();
        signing_state(&result)
    }

    fn turn_signing_on(&mut self) -> Result<SigningState, String> {
        let mut body = String::new();
        crate::gojson::encode(&json!({"status": "active"}), &mut body);
        let result = cloudflare_json(
            &self.token,
            "PATCH",
            &format!("{}/dnssec", self.zone_url()),
            Some(body),
        )
        .map_err(|e| refused("turn DNSSEC on", "DNS Edit", e))?
        .unwrap_or_default();
        signing_state(&result)
    }
}

/// Cloudflare's `active`, `pending`, `disabled`, `pending-disabled` and
/// `error`, in the capability's terms.
pub(super) fn signing_state(result: &J) -> Result<SigningState, String> {
    let status = result
        .get("status")
        .and_then(J::as_str)
        .unwrap_or("")
        .to_string();
    let signing = match status.as_str() {
        "active" => Signing::Active,
        "pending" => Signing::Pending,
        "disabled" => Signing::Off,
        "pending-disabled" => Signing::TurningOff,
        other => {
            return Err(format!(
                "Cloudflare reports DNSSEC status {} for this zone",
                crate::goerr::quote(other)
            ))
        }
    };
    let digest = result
        .get("digest")
        .and_then(J::as_str)
        .unwrap_or("")
        .trim();
    let ds = (signing != Signing::Off && !digest.is_empty()).then(|| Ds {
        key_tag: number(result.get("key_tag")),
        algorithm: number(result.get("algorithm")),
        digest_type: number(result.get("digest_type")),
        digest: digest.to_string(),
    });
    Ok(SigningState {
        signing,
        provider_status: status,
        ds,
    })
}
