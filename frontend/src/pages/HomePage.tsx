export default function HomePage() {
  return (
    <div style={{ maxWidth: '800px', margin: '0 auto' }}>
      <section style={{ marginBottom: 'var(--space-12)' }}>
        <h2 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '36px',
          marginBottom: 'var(--space-4)',
          color: 'var(--near-black)',
        }}>
          客户需求与产品智能匹配
        </h2>
        <p style={{
          fontSize: '18px',
          color: 'var(--olive-gray)',
          lineHeight: 1.6,
        }}>
          基于 RAG 技术的 B2B 客户需求分析系统，自动将客户需求与公司产品数据库进行匹配，
          帮助销售团队快速找到最佳匹配产品。
        </p>
      </section>

      <section style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))',
        gap: 'var(--space-6)',
        marginBottom: 'var(--space-12)',
      }}>
        <FeatureCard
          title="智能解析"
          description="支持 Excel 和文本输入，自动识别客户需求"
        />
        <FeatureCard
          title="精准匹配"
          description="关键词 + 语义相似度 + LLM 判读，三级匹配策略"
        />
        <FeatureCard
          title="灵活配置"
          description="权重、阈值、模型均可配置，适应不同场景"
        />
        <FeatureCard
          title="可视化报告"
          description="一键导出 Excel 匹配报告，方便存档和分享"
        />
      </section>

      <section style={{
        backgroundColor: 'var(--ivory)',
        padding: 'var(--space-8)',
        borderRadius: 'var(--radius-xl)',
        border: '1px solid var(--border-cream)',
      }}>
        <h3 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '25px',
          marginBottom: 'var(--space-4)',
        }}>
          快速开始
        </h3>
        <ol style={{
          paddingLeft: 'var(--space-6)',
          color: 'var(--charcoal-warm)',
          lineHeight: 2,
        }}>
          <li>进入 <a href="/products">产品管理</a> 页面，导入公司产品数据</li>
          <li>进入 <a href="/matching">匹配任务</a> 页面，上传客户需求</li>
          <li>配置匹配参数（权重、阈值、模型）</li>
          <li>执行匹配，下载匹配报告</li>
        </ol>
      </section>
    </div>
  )
}

function FeatureCard({ title, description }: { title: string; description: string }) {
  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-6)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
    }}>
      <h4 style={{
        fontFamily: 'var(--font-serif)',
        fontSize: '20px',
        marginBottom: 'var(--space-2)',
        color: 'var(--near-black)',
      }}>
        {title}
      </h4>
      <p style={{
        fontSize: '15px',
        color: 'var(--olive-gray)',
        lineHeight: 1.5,
      }}>
        {description}
      </p>
    </div>
  )
}
