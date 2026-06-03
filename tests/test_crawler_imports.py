"""验证爬虫 + 适配器模块导入与基本功能"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.adapter.wuyou_adapter import WuyouAdapter
from src.adapter.zhipin_adapter import ZhipinAdapter
from src.crawler.base import BaseCrawler
from src.crawler.wuyou import WuyouCrawler
from src.crawler.zhipin import ZhipinCrawler
from src.crawler.utils import random_user_agent, RateLimiter

print("=" * 50)
print("验证爬虫模块导入与基本功能")
print("=" * 50)

# 1. 适配器测试：API 字段名
sample_api = {
    "jobName": "Python开发",
    "companyName": "测试公司",
    "salary": "20K-30K",
    "cityName": "北京",
    "area": "海淀区",
    "degree": "本科",
    "experience": "3-5年",
    "companyType": "互联网",
    "companySize": "100-499人",
    "brandStage": "B轮",
    "tags": ["Java", "Spring", "MySQL"],
}

j1 = WuyouAdapter().adapt(sample_api)
j2 = ZhipinAdapter().adapt(sample_api)

assert j1.title == "Python开发", f"Wuyou title fail: {j1.title}"
assert j1.company == "测试公司"
assert j1.city == "北京"
assert j1.salary_raw == "20K-30K"
assert j1.education == "本科"
assert j1.experience == "3-5年"
assert j1.industry_raw == "互联网"
assert j1.company_size == "100-499人"
assert j1.funding_stage == "B轮"
assert "Java" in j1.skills
print(f"✅ WuyouAdapter (API字段): {j1.title} @ {j1.company} - {j1.city}")

assert j2.title == "Python开发"
assert j2.skills == ["Java", "Spring", "MySQL"]
print(f"✅ ZhipinAdapter (API字段): {j2.title} | skills: {j2.skills}")

# 2. 适配器测试：旧版字段名兼容
sample_old = {
    "title": "Java开发",
    "company": "旧公司",
    "salary_raw": "15K-25K",
    "city": "上海",
    "experience": "1-3年",
    "education": "本科",
}
j3 = WuyouAdapter().adapt(sample_old)
assert j3.title == "Java开发"
assert j3.salary_raw == "15K-25K"
assert j3.city == "上海"
print(f"✅ WuyouAdapter (旧版兼容): {j3.title} @ {j3.company} - {j3.city}")

# 3. Utils
ua = random_user_agent()
assert ua.startswith("Mozilla")
rl = RateLimiter(min_interval=1.0)
print(f"✅ Random UA: {ua[:50]}...")
print(f"✅ RateLimiter(interval=1.0)")

# 4. 爬虫结构
wc = WuyouCrawler(delay=5)
zc = ZhipinCrawler(delay=6)
assert hasattr(wc, "fetch_list")
assert hasattr(wc, "crawl")
assert hasattr(zc, "fetch_list")
assert hasattr(zc, "crawl")
print(f"✅ WuyouCrawler (Playwright)")
print(f"✅ ZhipinCrawler (Playwright)")

print("\n" + "=" * 50)
print("🎯 所有测试通过")
print("=" * 50)
