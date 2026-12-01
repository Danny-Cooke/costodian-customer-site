output "bucket_name" {
  description = "The bucket requests for help and the replies to them are kept in."
  value       = aws_s3_bucket.support.id
}

output "bucket_arn" {
  description = "The ARN of the support bucket."
  value       = aws_s3_bucket.support.arn
}

output "key_arn" {
  description = "The key the support bucket is encrypted with."
  value       = aws_kms_key.support.arn
}
