Component({
  data: {
    selected: 0,
    color: '#999999',
    selectedColor: '#3A7BFF',
    list: [
      {
        pagePath: '/pages/index/index',
        text: '首页',
        iconPath: '/images/tabbar/home_gray.png',
        selectedIconPath: '/images/tabbar/home_blue.png',
      },
      {
        pagePath: '/pages/curve/curve',
        text: '数据记录',
        iconPath: '/images/tabbar/health_gray.png',
        selectedIconPath: '/images/tabbar/health_blue.png',
      },
      {
        pagePath: '/pages/user/user',
        text: '我的',
        iconPath: '/images/tabbar/profile_gray.png',
        selectedIconPath: '/images/tabbar/profile_blue.png',
      },
    ],
  },

  methods: {
    switchTab(e) {
      const { index, path } = e.currentTarget.dataset;
      if (index === this.data.selected) return;

      wx.switchTab({ url: path });
      this.setData({ selected: index });
    },
  },
});
