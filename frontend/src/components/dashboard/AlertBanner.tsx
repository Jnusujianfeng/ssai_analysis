import React from 'react';
import { Alert } from 'antd';

interface ErrorSource {
  name: string;
  error: string;
}

interface AlertBannerProps {
  errorSources: ErrorSource[];
}

const AlertBanner: React.FC<AlertBannerProps> = ({ errorSources }) => {
  if (!errorSources || errorSources.length === 0) {
    return null;
  }

  const description = (
    <ul style={{ margin: 0, paddingLeft: 20 }}>
      {errorSources.map((src, i) => (
        <li key={i}>
          <strong>{src.name}</strong>: {src.error}
        </li>
      ))}
    </ul>
  );

  return (
    <Alert
      type="warning"
      message={`${errorSources.length} data source(s) in error state`}
      description={description}
      showIcon
      closable
    />
  );
};

export default AlertBanner;
