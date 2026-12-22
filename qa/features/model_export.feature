@p1 @api @export @storage @ml
Feature: Model export
  Users must be able to export registered models to deployment formats.

  Scenario: Request ONNX export
    Given a registered model exists and its artifact is available
    When I request an export for the model with format "onnx"
    Then the response status should be 201

  Scenario: Requested export waits for the worker
    Given a registered model exists and its artifact is available
    When I request an export for the model with format "onnx"
    Then the export status should be "queued" and the artifact URI should be empty

  Scenario: Worker converts a queued ONNX export
    Given an ONNX export is queued for a registered model
    When the worker processes one export
    Then the export status should be "succeeded" and the ONNX artifact should exist in storage

  Scenario: INT8 export requires a calibration dataset
    Given an INT8 export is queued and no calibration dataset exists for its dataset version
    When the worker processes one export
    Then the export status should be "failed" and the error should mention the calibration dataset

  Scenario: CoreML conversion is reported as unavailable
    Given a CoreML export is queued for a registered model
    When the worker processes one export
    Then the export status should be "failed" with a readable error

  Scenario: Reject unsupported export format
    Given a registered model exists
    When I request an export for the model with format "tflite"
    Then the response status should be 400
