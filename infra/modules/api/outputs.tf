output "api_url" {
  value = aws_apigatewayv2_api.this.api_endpoint
}

output "api_key_parameter" {
  value = aws_ssm_parameter.api_key.name
}
