# Security Policy

## Supported Versions

We actively support the following versions with security updates:

| Version | Supported          | Notes                                    |
| ------- | ------------------ | ---------------------------------------- |
| 0.x     | :white_check_mark: | Current development, actively maintained |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

### Reporting Process

1. **Email:** Send details to the maintainer (see GitHub profile)

2. **Include:**
   - Type of vulnerability
   - Full paths of source files related to the vulnerability
   - Step-by-step instructions to reproduce
   - Proof-of-concept or exploit code (if possible)
   - Impact of the vulnerability
   - Suggested fix (if you have one)

3. **Response Time:**
   - Initial response: Within 48 hours
   - Status update: Within 7 days
   - Resolution timeline: Depends on severity

### What to Expect

1. **Acknowledgment:** We'll confirm receipt of your report within 48 hours
2. **Investigation:** We'll investigate and validate the vulnerability
3. **Updates:** You'll receive updates on our progress every 7 days
4. **Resolution:** We'll work on a fix and coordinate release timing
5. **Credit:** You'll be credited in release notes (unless you prefer anonymity)

### Disclosure Policy

- We follow **coordinated disclosure**
- Please allow us reasonable time to address the issue before public disclosure
- We aim to release security fixes within 90 days of initial report
- Critical vulnerabilities may be expedited

## Security Best Practices for Users

### API Key Management

**NEVER commit your API keys to version control!**

```bash
# ❌ BAD — Don't do this
export TAVILY_API_KEY=tvly-abc123...
git add .env
git commit -m "Add config"

# ✅ GOOD — Use .env file (gitignored)
cp .env.example .env
# Edit .env with your keys — it's in .gitignore
```

**Best Practices:**

1. **Use `.env` files** for API keys, never hardcode in source
2. **Verify `.env` is in `.gitignore`** (it is by default)
3. **Rotate keys regularly** — especially if you suspect exposure
4. **Use separate keys** for development and production
5. **Monitor usage** — check Tavily and OpenRouter dashboards for unexpected activity

### Tavily API Key

- Free tier: 1,000 searches/month
- Use `--dry-run` to test queries without consuming quota
- Monitor usage at [tavily.com/dashboard](https://tavily.com)

### OpenRouter API Key

- Pay-per-use — set spending limits in your OpenRouter dashboard
- Default model (`gemini-2.0-flash`) is cheap (~$0.001/call)
- Monitor usage at [openrouter.ai/activity](https://openrouter.ai/activity)

### CI/CD Security

When using in CI/CD pipelines:

```yaml
# ✅ GOOD — Use encrypted secrets
env:
  TAVILY_API_KEY: ${{ secrets.TAVILY_API_KEY }}
  OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}

# ❌ BAD — Never expose keys in logs
- run: echo "Key: $TAVILY_API_KEY"  # DON'T DO THIS
```

## For Contributors

If you're contributing code:

1. **Never commit secrets** — Use environment variables via `src/config.py`
2. **Validate all inputs** — Sanitize user-provided ICP content
3. **Don't log secrets** — Ensure API keys never appear in log output
4. **Keep dependencies updated** — Check for known vulnerabilities

### Code Review Checklist

Security considerations for code reviewers:

- [ ] No hardcoded credentials or API keys
- [ ] Input validation for user-provided data (ICP files, CLI args)
- [ ] Error messages don't leak API keys or sensitive information
- [ ] Dependencies are up to date
- [ ] LLM prompts don't contain sensitive data from `.env`
- [ ] CSV output doesn't contain API keys or internal data

## Contact

**Security Issues:** See maintainer's GitHub profile for contact

**General Issues:** [GitHub Issues](https://github.com/Catafal/lead-gen-factory/issues)

---

**Last Updated:** 2026-03-06
