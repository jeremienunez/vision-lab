use std::collections::BTreeMap;

use serde_json::Value;

/// Flattens a JSON object written by the Python worker into the string map exposed by the API.
pub(crate) fn string_map_from_json(value: Value) -> Option<BTreeMap<String, String>> {
    let Value::Object(object) = value else {
        return None;
    };

    Some(
        object
            .into_iter()
            .map(|(key, value)| (key, json_value_to_string(value)))
            .collect(),
    )
}

fn json_value_to_string(value: Value) -> String {
    match value {
        Value::String(value) => value,
        Value::Null => "null".to_owned(),
        Value::Bool(value) => value.to_string(),
        Value::Number(value) => value.to_string(),
        Value::Array(_) | Value::Object(_) => value.to_string(),
    }
}
