import React from 'react';
import { isValidElement } from 'react';
import { ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';
import './Card.css';

export function Card({ children, className = '', onClick = null, hoverable = false, ...props }) {
  return (
    <div
      className={`ui-card ${hoverable ? 'ui-card-hoverable' : ''} ${className}`}
      onClick={onClick}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({ children, className = '', title, subtitle, actions }) {
  return (
    <div className={`ui-card-header ${className}`}>
      {(title || subtitle) ? (
        <div className="ui-card-header-text">
          {title && <h3 className="ui-card-title">{title}</h3>}
          {subtitle && <p className="ui-card-subtitle">{subtitle}</p>}
        </div>
      ) : null}
      {children}
      {actions && <div className="ui-card-actions">{actions}</div>}
    </div>
  );
}

export function CardBody({ children, className = '', noPadding = false }) {
  return (
    <div className={`ui-card-body ${noPadding ? 'ui-card-body-no-padding' : ''} ${className}`}>
      {children}
    </div>
  );
}

export function CardFooter({ children, className = '' }) {
  return <div className={`ui-card-footer ${className}`}>{children}</div>;
}

export function MetricCard({
  icon: Icon,
  title,
  value,
  change = null,
  isPositive = true,
  changeLabel = 'vs last period',
  subtitle = null,
  colorScheme = 'primary', // primary, success, warning, error, info
  onClick = null,
  className = '',
}) {
  return (
    <div
      className={`metric-card metric-card-${colorScheme} ${onClick ? 'metric-card-clickable' : ''} ${className}`}
      onClick={onClick}
    >
      <div className="metric-header">
        <span className="metric-title">{title}</span>
        {Icon && (
          <div className="metric-icon-wrap">
            {isValidElement(Icon) ? Icon : <Icon size={20} />}
          </div>
        )}
      </div>

      <div className="metric-value-container">
        <span className="metric-value">{value}</span>
      </div>

      {(change !== null || subtitle) && (
        <div className="metric-footer">
          {change !== null && (
            <div className={`metric-change ${isPositive ? 'trend-positive' : 'trend-negative'}`}>
              {isPositive ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}
              <span>{change}</span>
            </div>
          )}
          <span className="metric-change-label">{subtitle || changeLabel}</span>
        </div>
      )}
    </div>
  );
}

export default Card;
