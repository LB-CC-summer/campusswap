<script setup lang="ts">
/**
 * 安全提示页（W-3）
 * -----------------------------------------------------------------------------
 * 原来 `/safety` 是 `redirect: '/'`，点进来直接回首页等于没这一页；
 * 这里改成静态说明页，文案复用详情页与聊天页已有的安全提示口径，不新增承诺。
 * 交易说明只描述本平台真实能力（信息展示、不代收货款），不写没做的担保/客服功能。
 */
</script>

<template>
  <div class="page">
    <h1 class="page__title">安全提示</h1>
    <p class="page__lead">
      校易集只提供校内闲置信息展示，不代收货款，也不担保交易。同校不等于零风险，交接前后多留意几步。
    </p>

    <section class="card safe">
      <h2 class="safe__h">当面验货，再付款</h2>
      <p class="safe__p">
        面交建议约在白天、校内的公共区域（图书馆门口、食堂门口、宿舍楼下）。先看实物、确认功能正常再付钱；平台不代收货款，也没有所谓的「官方收款码」。
      </p>
    </section>

    <section class="card safe">
      <h2 class="safe__h">别提前转定金</h2>
      <p class="safe__p">
        没见过实物或没拿到货之前，不转定金、不扫陌生二维码、不点来历不明的链接。对方越催越要慢一点，拿不准就换一件。
      </p>
    </section>

    <section class="card safe">
      <h2 class="safe__h">校区一致，邮寄先说清楚</h2>
      <p class="safe__p">
        商品挂在哪个校区，就在哪个校区当面交易；支持邮寄的，运费和发货时间先谈好。保留平台里的沟通记录，别轻易转到别的渠道。
      </p>
    </section>

    <section class="card safe">
      <h2 class="safe__h">保护个人信息</h2>
      <p class="safe__p">
        不公开手机号、微信号或精确到门牌号的地址。交换联系方式前先确认对方身份，遇到言行可疑的人及时停止交易。
      </p>
    </section>

    <section class="card safe">
      <h2 class="safe__h">遇到问题怎么办</h2>
      <p class="safe__p">
        保留聊天记录、付款凭证和对方账号信息；金额或人身安全受到威胁时，及时联系学校保卫处或拨打 110。
      </p>
    </section>
  </div>
</template>

<style scoped>
.page {
  padding-bottom: var(--space-24);
}

.page__title {
  margin: 0 0 var(--space-8);
  font-size: var(--font-size-3xl);
  font-weight: var(--font-weight-bold);
  line-height: var(--leading-tight);
}

.page__lead {
  margin: 0 0 var(--space-16);
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
  color: var(--color-text-2);
}

.safe {
  margin-top: var(--space-12);
  padding: var(--space-16);
}

.safe__h {
  margin: 0 0 var(--space-6);
  font-size: var(--font-size-base);
  font-weight: var(--font-weight-medium);
  color: var(--color-text-1);
}

.safe__p {
  margin: 0;
  font-size: var(--font-size-sm);
  line-height: var(--leading-normal);
  color: var(--color-text-2);
}
</style>
