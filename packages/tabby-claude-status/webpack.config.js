const path = require('path')

module.exports = {
  mode: 'production',
  entry: './src/index.ts',
  target: 'node',
  devtool: false,
  output: {
    path: path.resolve(__dirname, 'dist'),
    filename: 'index.js',
    libraryTarget: 'umd',
  },
  resolve: { extensions: ['.ts', '.js'] },
  module: {
    rules: [{ test: /\.ts$/, use: { loader: 'ts-loader' } }],
  },
  externals: {
    '@angular/core': 'commonjs @angular/core',
    '@angular/common': 'commonjs @angular/common',
    'rxjs': 'commonjs rxjs',
    'tabby-core': 'commonjs tabby-core',
    'tabby-terminal': 'commonjs tabby-terminal',
  },
  optimization: { minimize: false },
}
