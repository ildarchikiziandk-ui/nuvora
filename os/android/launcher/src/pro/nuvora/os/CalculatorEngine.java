package pro.nuvora.os;
import java.math.BigDecimal;
import java.math.MathContext;
/** Bounded arithmetic parser; never evaluates code. Percent is unary /100. */
final class CalculatorEngine {
    private final String s;private int p,depth;private static final MathContext MC=new MathContext(16);
    private CalculatorEngine(String s){this.s=s.replace('×','*').replace('÷','/').replace('−','-').replace(',','.').replace(" ","");if(this.s.length()>500)throw new IllegalArgumentException("Выражение слишком длинное");}
    static String calculate(String s){CalculatorEngine e=new CalculatorEngine(s);BigDecimal v=e.sum();if(e.p!=e.s.length())throw new IllegalArgumentException("Проверь выражение");if(v.precision()>200||Math.abs(v.scale())>1000)throw new IllegalArgumentException("Число слишком большое");return v.stripTrailingZeros().toPlainString();}
    private boolean eat(char c){if(p<s.length()&&s.charAt(p)==c){p++;return true;}return false;}
    private BigDecimal sum(){BigDecimal a=product();while(p<s.length()){if(eat('+'))a=a.add(product(),MC);else if(eat('-'))a=a.subtract(product(),MC);else break;}return a;}
    private BigDecimal product(){BigDecimal a=value();while(p<s.length()){if(eat('*'))a=a.multiply(value(),MC);else if(eat('/')){BigDecimal b=value();if(b.signum()==0)throw new IllegalArgumentException("На ноль делить нельзя");a=a.divide(b,MC);}else break;}return a;}
    private BigDecimal value(){if(++depth>32)throw new IllegalArgumentException("Слишком много вложений");BigDecimal v;
        if(eat('+'))v=value();else if(eat('-'))v=value().negate();else if(eat('(')){v=sum();if(!eat(')'))throw new IllegalArgumentException("Закрой скобку");}
        else{int start=p;while(p<s.length()&&(Character.isDigit(s.charAt(p))||s.charAt(p)=='.'))p++;if(start==p)throw new IllegalArgumentException("Нужно число");try{v=new BigDecimal(s.substring(start,p),MC);}catch(NumberFormatException e){throw new IllegalArgumentException("Проверь число");}}
        while(eat('%'))v=v.divide(new BigDecimal(100),MC);depth--;return v;}
}
